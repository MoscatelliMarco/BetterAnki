// Expand visible panels by the bird's footprint. These are preferences for
// flight planning, never platforms or collision surfaces.
const birdPanelSelector = "#preferences[open], #popup[open], #ba-finder[open], .dropmenu:not([hidden]), .xpPanel, .deckSummary";
function birdPanels(size) {
  const panels = [];
  for (const el of document.querySelectorAll(birdPanelSelector)) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || r.right <= 0 || r.left >= innerWidth ||
        r.bottom <= 0 || r.top >= innerHeight || getComputedStyle(el).visibility === "hidden") continue;
    panels.push({left:r.left-size/2-10, right:r.right+size/2+10,
      top:r.top-10, bottom:r.bottom+size+10});
  }
  return panels;
}

function birdOverlaps(rects,x,y) {
  return rects.some(r => x>r.left && x<r.right && y>r.top && y<r.bottom);
}

// Coordinates describe the bird's feet. Plan once at takeoff, including only
// the visible portion of the current question/answer and its media.
function cardObstacles(from, to, size, bounds) {
  const card = document.querySelector(".webReview article, #qa");
  if (!card) return [];
  const viewport = card.id === "qa" ? {top:0,bottom:innerHeight} : card.getBoundingClientRect();
  const top = Math.max(bounds.ceiling,viewport.top);
  const bottom = Math.min(bounds.top ?? bounds.floor,viewport.bottom);
  const left = Math.min(from,to)-size/2, right = Math.max(from,to)+size/2;
  const obstacles = [];
  function add(r) {
    if (!r.width || !r.height || r.right <= left || r.left >= right || r.bottom <= top || r.top >= bottom) return;
    obstacles.push({left:r.left-size/2-6, right:r.right+size/2+6,
      top:Math.max(top,r.top)-8, bottom:Math.min(bottom,r.bottom)+size+8});
  }
  const media = "img,video,canvas,svg,iframe,math,mjx-container,.katex";
  const walker = document.createTreeWalker(card, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (node.nodeType === Node.TEXT_NODE)
        return node.data.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      if (node.matches("script,style,template,[hidden]")) return NodeFilter.FILTER_REJECT;
      const style = getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0")
        return NodeFilter.FILTER_REJECT;
      if (node.matches(media) || style.backgroundImage.startsWith("url(")) {
        add(node.getBoundingClientRect());
        return NodeFilter.FILTER_REJECT;
      }
      return NodeFilter.FILTER_SKIP;
    }
  });
  const range = document.createRange();
  while (walker.nextNode()) {
    range.selectNodeContents(walker.currentNode);
    for (const rect of range.getClientRects()) add(rect);
  }
  return obstacles;
}

function flightPoint(path, t) {
  const {from, target, feet, landing, cruise, climb} = path;
  // Ease out of the launch, glide across the clear lane, flare to land.
  const blend = n => n*n*(3-2*n);
  const rise = blend(Math.min(1,t/climb)), drop = blend(Math.max(0,1-(1-t)/climb));
  const u = Math.max(0,Math.min(1,(t-path.begin)/(path.end-path.begin)));
  // Coast immediately, even during the climb. The rest of the route still
  // waits for button clearance. Both components reach zero speed at touchdown.
  const coast = Math.min(1,t/path.end);
  const drift = 1-(1-coast)**2/(1+path.drag*coast);
  const progress = path.carry*drift + (1-path.carry)*blend(u);
  const x = from + (target-from)*progress;
  const flutter = Math.sin(t*Math.PI)*(2.4*Math.sin(t*7*Math.PI)+1.2*Math.sin(t*3*Math.PI));
  const y = feet+(cruise-feet)*rise+(landing-cruise)*drop+flutter;
  return {x,y};
}

function birdRoute(from, feet, target, landing, size, bounds, studying, velocity = 0, leaving = false) {
  const distance = Math.abs(target-from);
  const obstacles = studying ? cardObstacles(from,target,size,bounds) : [];
  const panels = birdPanels(size).filter(r => r.left<Math.max(from,target) && r.right>Math.min(from,target));
  const high = bounds.ceiling+size+10;
  const limit = bounds.top ?? bounds.floor;
  const low = Math.max(high, (panels.length ? limit : Math.min(landing,feet,limit))-10);
  const preferred = leaving ? low : high+(low-high)*(Math.random() < .38 ? .12+Math.random()*.38 : .55+Math.random()*.38);
  const levels = [preferred,low,high];
  for (let h=high+18; h<low; h+=18) levels.push(h);
  let best, cost = Infinity;
  const steps = Math.max(32, Math.ceil(distance/12));
  const crosses = bounds.buttons?.length && Math.min(from,target)-size/2 < bounds.right &&
    Math.max(from,target)+size/2 > bounds.left;
  for (const cruise of levels) {
    for (const climb of [.39,.23]) {
      let score = Math.abs(cruise-preferred) + (climb < .3 ? 40 : 0);
      if (score >= cost) continue;
      const vertical = Math.abs(feet-cruise)+Math.abs(landing-cruise);
      const duration = .65+Math.hypot(distance,vertical)/330;
      // When leaving the floor beside a button, clear its lip before
      // crossing. Use the same timing when comparing routes and flying.
      const delay = y => crosses && y>bounds.top && cruise<bounds.top ?
        climb*Math.sqrt((y-bounds.top)/(y-cruise)) : 0;
      const begin = delay(feet), end = 1-delay(landing);
      // Match the incoming horizontal speed at t=0. A short runway increases
      // drag instead of clipping the speed or overshooting the destination.
      const speed = distance ? Math.abs(velocity)*duration*end/distance : 0;
      const clearance = target>from ? bounds.left-size/2-from : from-bounds.right-size/2;
      const carry = Math.min(.72, speed/2, begin && distance ? Math.max(0,clearance/distance) : 1);
      const drag = carry ? speed/carry-2 : 0;
      const path = {from,feet,target,landing,cruise,climb,duration,begin,end,carry,drag};
      for (let i=1;i<steps && score<cost;i++) {
        const {x,y} = flightPoint(path,i/steps);
        if (birdOverlaps(panels,x,y)) score += 50000;
        if (birdOverlaps(obstacles,x,y)) score += 10000;
      }
      if (score < cost) { cost = score; best = path; }
    }
  }
  return best;
}
