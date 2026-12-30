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

// Ramp up for the first fifth of a leg and brake only for a landing or turn.
function flightTravel(u, leaving = false) {
  const brake = leaving ? 0 : .24;
  return (u < .2 ? u*u/.4 : u > 1-brake ?
    1-.1-brake/2-(1-u)**2/(2*brake) : u-.1) / (.9-brake/2);
}

function flightPoint(path, t) {
  const {from,target,feet,landing,cruise,climb,leaving,turnX,bankAt} = path;
  const returning = bankAt != null && t > bankAt;
  const start = returning ? bankAt : path.begin;
  const end = returning ? path.end : bankAt ?? path.end;
  const u = Math.max(0,Math.min(1,(t-start)/(end-start)));
  const travel = flightTravel(u,leaving);
  const coast = Math.min(1,t/path.end);
  const drift = 1-(1-coast)**(leaving ? 1 : 2)/(1+path.drag*coast);
  const progress = path.carry*drift + (1-path.carry)*travel;
  const x = returning ? turnX+(target-turnX)*progress : from+((turnX ?? target)-from)*progress;

  const blend = n => n*n*(3-2*n);
  const rise = blend(Math.min(1,t/climb));
  const drop = blend(Math.max(0,1-(1-t)/path.descent));
  const flutter = Math.sin(t*Math.PI)*(3*Math.sin(t*path.duration*9)+1.5*Math.sin(t*path.duration*15));
  // Keep rising through the reversal so the two legs trace a rounded turn.
  const bank = turnX == null ? 0 : path.bankLift*blend(Math.max(0,Math.min(1,
    .5+(t-bankAt)*path.duration/1.05)))*(1-drop);
  const y = feet+(cruise-feet)*rise+(landing-cruise)*drop-bank+
    path.sink*t*(1-t)**2+flutter;
  return {x,y};
}

function birdRoute(from, feet, target, landing, size, bounds, studying,
    {velocity = 0, leaving = false, vy = 0, turnX} = {}) {
  const far = turnX ?? target;
  const outbound = Math.abs(far-from), inbound = Math.abs(far-target);
  const distance = outbound+inbound;
  const obstacles = studying ? cardObstacles(from,far,size,bounds) : [];
  const panels = birdPanels(size).filter(r => r.left<Math.max(from,far) && r.right>Math.min(from,far));
  const high = bounds.ceiling+size+10;
  const crosses = bounds.buttons?.length && Math.min(from,far)-size/2 < bounds.right &&
    Math.max(from,far)+size/2 > bounds.left;
  const limit = crosses ? bounds.top : bounds.floor;
  const low = Math.max(high,limit-10);
  if (leaving) landing = Math.min(landing,low);
  // A short trip should stay close to the floor, even on a tall display.
  // An incoming bird that already has height can glide straight to its feet.
  const lift = Math.min(size*2.7,distance*(.13+Math.random()*.12)+size*.45);
  const descending = feet+size*.6 < landing && feet <= low;
  const overhead = crosses && !leaving ? limit-size*.8 : low;
  const preferred = Math.max(high,Math.min(overhead,leaving ? landing :
    descending ? feet : Math.min(feet,landing)-lift));
  const levels = [preferred,low,high];
  for (let h=high+18; h<low; h+=18) levels.push(h);
  let best, cost = Infinity;
  const steps = Math.max(32, Math.ceil(distance/12));
  const runway = center => Math.max(0,bounds.left-size/2-center,center-bounds.right-size/2);
  const pace = leaving ? 305 : 265;
  for (const cruise of levels) {
    for (const span of [.46,.28]) {
      let score = Math.abs(cruise-preferred) + (span < .3 ? 40 : 0);
      if (score >= cost) continue;
      const bankLift = inbound ? Math.min(size,cruise-high) : 0;
      const vertical = Math.abs(feet-cruise)+Math.abs(landing-cruise);
      const outTime = .42+Math.hypot(outbound,inbound ? feet-cruise : vertical)/pace;
      const backTime = inbound ? .32+Math.hypot(inbound,landing-cruise+bankLift)/pace : 0;
      let duration = outTime+backTime;
      const bankAt = inbound ? outTime/duration : undefined;
      // Close to a button, clear its lip earlier in the flight. Reserve
      // enough time to travel across even when both ends are tight.
      const timing = (center,y,portion,leg,seconds) => {
        const fraction = seconds/duration;
        if (!crosses || y<=limit || cruise>=limit) return [portion*fraction,0];
        const room = runway(center);
        const ramp = Math.min(portion,(.6+room/pace)/seconds);
        const clear = ramp*Math.sqrt((y-limit+5)/(y-cruise));
        const delay = Math.max(0,clear-Math.sqrt(.3*room/Math.max(1,leg)));
        return [ramp*fraction,delay*fraction];
      };
      const [climb,begin] = timing(from,feet,span,outbound,outTime);
      const glide = inbound ? .82 : descending && cruise === feet ? 1 : span+.04;
      const [descent,brake] = timing(target,landing,glide,inbound || outbound,backTime || outTime);
      const end = 1-brake;
      const legEnd = bankAt ?? end;
      duration = Math.max(duration,outbound/pace/(legEnd-begin));
      if (inbound) duration = Math.max(duration,inbound/pace/(end-bankAt));
      // Match the incoming horizontal speed at t=0. A short runway increases
      // drag instead of clipping the speed or overshooting the destination.
      const speed = distance ? Math.abs(velocity)*duration*end/distance : 0;
      const slope = leaving ? 1 : 2;
      const carry = Math.min(leaving ? 1 : .72, speed/slope, begin && distance ? runway(from)/distance : 1);
      const drag = carry ? speed/carry-slope : 0;
      const sink = Math.min(vy*duration,2*Math.max(0,landing-feet));
      const path = {from,feet,target,landing,cruise,climb,descent,duration,begin,end,carry,drag,sink,leaving};
      if (bankAt) Object.assign(path,{turnX,bankAt,bankLift});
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
