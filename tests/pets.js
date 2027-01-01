// Run the real controller with a local clock so rare behaviours don't slow the
// desktop test down. These bindings stay inside the test's function scope.
let time = 0, timer = 0, random = .5;
const pending = new Map();
const performance = {now:() => time};
const Math = Object.create(window.Math);
Math.random = () => random;
const requestAnimationFrame = fn => { pending.set(++timer, fn); return timer; };
let timeoutDelay;
const setTimeout = (fn, delay) => {
  timeoutDelay = delay;
  return requestAnimationFrame(() => {
    fn();
    const next = pending.get(timer);
    pending.delete(timer);
    next?.();
  });
};
const cancelAnimationFrame = id => pending.delete(id);
const clearTimeout = cancelAnimationFrame;
const check = (ok, message) => { if (!ok) throw new Error(message); };
const step = ms => {
  time += ms;
  for (const [id,fn] of [...pending]) if (pending.delete(id)) fn();
};
const prefs = {showPet:true,pet:"cat",petPages:"all",petSize:"small",petSpeech:false};
const host = () => document.querySelector("#ba-pet");
prefs.petPages = "study";
for (const kind of ["cat","dog"]) {
  for (const [roll, expected, side] of [[0,"walk","left"], [.39,"walk","left"], [.4,"walk","right"], [.79,"walk","right"], [.8,"emerge","dig"], [.99,"emerge","dig"]]) {
    prefs.pet = kind;
    random = roll;
    const scene = studyPet(false, {suspended:true});
    const dialog = document.createElement("div");
    document.body.append(dialog);
    scene.previewReview(dialog, {width:700,height:80,edges:[240,460]}, true);
    const actor = host();
    const pixels = canvas => canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height)
      .data.filter((value,i) => i%4===3 && value).length;
    const [sprite,soil] = actor.shadowRoot.querySelectorAll("canvas");
    if (expected === "emerge") {
      check(actor.dataset.motion === "emerge" && !pixels(sprite), kind+" starts underground at "+roll);
      step(900);
      const halfway = pixels(sprite);
      check(halfway && pixels(soil), kind+" emerges through flying soil");
      step(1100);
      check(actor.dataset.motion === "rest" && pixels(sprite)>halfway && !pixels(soil), kind+" lands");
    } else if (side === "left") {
      check(actor.dataset.motion === "walk" && actor.getBoundingClientRect().right===0,
        kind+" walks in from left at "+roll);
      step(40);
      check(actor.getBoundingClientRect().right>0, kind+" walks right");
    } else {
      check(actor.dataset.motion === "walk" && actor.getBoundingClientRect().left===700 &&
        actor.style.clipPath, kind+" walks in at the sidebar boundary at "+roll);
      step(40);
      check(actor.getBoundingClientRect().left<700, kind+" walks left");
    }
    scene.restore({kind,fraction:.5});
    actor.setPointerCapture = () => {};
    actor.onpointerdown(new PointerEvent("pointerdown",{clientX:350,clientY:100}));
    actor.onpointermove(new PointerEvent("pointermove",{clientX:1100,clientY:100}));
    step(40);
    check(actor.getBoundingClientRect().right===700, kind+" drag stops at sidebar");
    scene.suspend();
    dialog.remove();
  }
}
random = .5;
prefs.pet = "cat";
prefs.petPages = "all";
{
  // Standing on Show Answer and revealing taller/wider rating buttons (or
  // answering back to Show Answer) must not knock the pet away with stars.
  const scene = studyPet(true);
  scene.buttons(1280, 62, [530, 750]);
  scene.restore({kind:"cat", fraction:640/1280, height:62});
  step(20);
  scene.buttons(1280, 70, [380, 496, 508, 624, 636, 752, 764, 880]);
  step(40);
  check(host().dataset.motion !== "bump" && !host().hasAttribute("data-stunned"),
    "Revealing taller rating buttons must not stun a pet on Show Answer");
  check(Math.abs(host().getBoundingClientRect().bottom - (innerHeight - 70)) < 2,
    "Pet should ride smoothly onto taller rating buttons");
  scene.restore({kind:"cat", fraction:850/1280, height:70});
  step(20);
  scene.buttons(1280, 62, [530, 750]);
  step(40);
  check(host().dataset.motion === "fall" && !host().hasAttribute("data-stunned"),
    "Answering to a narrower Show Answer should drop the pet without stars");
  scene.restore({kind:"cat", fraction:440/1280, height:0});
  step(20);
  scene.buttons(1280, 62, [530, 750]);
  step(20);
  scene.buttons(1280, 62, [380, 496, 508, 624, 636, 752, 764, 880]);
  step(20);
  check(host().dataset.motion === "bump",
    "Rating buttons expanding into a floor pet must still bump it");
  step(150);
  check(host().dataset.motion === "bump" && host().hasAttribute("data-stunned"),
    "Rating buttons expanding into a floor pet must stun it after impact");
  scene.suspend();
  host()?.remove();
}
for (random of [.1, .5, .99]) {
  const dashboard = studyPet(false, {startup:true});
  const scheduled = timer;
  dashboard.refresh();
  check(!host() && timer === scheduled && timeoutDelay >= 500 && timeoutDelay <= 3000,
    "Startup should schedule one delayed entrance");
  if (random === .1) {
    prefs.showPet = false;
    dashboard.refresh();
    check(!pending.has(scheduled), "Turning off the pet should cancel its entrance");
    prefs.showPet = true;
    dashboard.refresh();
  } else step(timeoutDelay);
  check(host()?.dataset.baPet === "cat", "Pet should appear after startup or manual activation");
  prefs.petPages = "study";
  dashboard.refresh();
  for (let i=0;i<360 && document.querySelector("[data-ba-pet]");i++) step(40);
  check(!document.querySelector("[data-ba-pet]"), "Dashboard pet should depart when hidden by petPages");
  dashboard.suspend();
  prefs.petPages = "all";
}
// Resize on the first few pixels of a walk, then close Settings mid-resize.
for (const [kind,roll,sign] of [["cat",.1,1],["dog",.5,-1]]) {
  prefs.pet = kind;
  random = roll;
  const dialog = document.createElement("dialog");
  document.body.append(dialog);
  dialog.showModal();
  const preview = studyPet(false,{suspended:true});
  preview.previewReview(dialog,{},true);
  step(40);
  const before = preview.previewState().pose;
  prefs.petSize = "big";
  preview.refresh();
  step(40);
  const scene = preview.previewState();
  const delta = (scene.pose.fraction-before.fraction)*innerWidth*sign;
  check(delta>0 && delta<3,kind+" jumped while resizing at the screen edge: "+delta);
  preview.endPreview();
  dialog.remove();
  const review = studyPet(true,{suspended:true});
  review.resumeScene(JSON.parse(JSON.stringify(scene)));
  step(40);
  const after = review.pose();
  check(after.animation.motion.mode==="walk" && after.animation.size>scene.pose.animation.size &&
    after.animation.size<106 && Math.abs(after.fraction-scene.pose.fraction)*innerWidth<4,
    kind+" lost its walk or resize on closing Settings");
  review.suspend();
  preview.suspend();
  document.querySelectorAll("[data-ba-pet]").forEach(el => el.remove());
  prefs.petSize = "small";
}

// Open a modal directly over a flight. Its landing must not happen on open.
{
  prefs.pet = "bird";
  const review = studyPet(true);
  review.restore({kind:"bird",fraction:.5,height:innerHeight/2,flying:true,facing:1});
  step(40);
  const scene = review.previewState();
  review.suspend();
  const dialog = document.createElement("dialog");
  dialog.id = "preferences";
  dialog.style.cssText = "width:80vw;height:90vh";
  document.body.append(dialog);
  dialog.showModal();
  const preview = studyPet(false,{suspended:true});
  preview.previewReview(dialog,scene,true);
  // The browser queues toggle after showModal. Run it within this clock tick.
  dialog.dispatchEvent(new ToggleEvent("toggle",{newState:"open"}));
  const opened = preview.pose();
  check(opened.animation.motion.start===scene.pose.animation.motion.start &&
    opened.animation.motion.target===scene.pose.animation.motion.target,
    "Settings rerouted a flight through the dialog");
  check(opened.flying && opened.fraction===scene.pose.fraction && opened.height===scene.pose.height,
    "Opening Settings landed the bird mid-flight");
  step(80);
  const closing = preview.previewState();
  preview.endPreview();
  dialog.remove();
  review.resumeScene(closing);
  const after = review.pose();
  check(after.flying && after.animation.motion.start===closing.pose.animation.motion.start &&
    after.fraction===closing.pose.fraction && after.height===closing.pose.height,
    "Closing Settings broke the flight");
  review.suspend();
  document.querySelectorAll("[data-ba-pet]").forEach(el => el.remove());
}

// The overview footer belongs to a different document from Settings.
{
  const footer = document.createElement("footer");
  footer.id = "ba-native-deck-footer";
  footer.innerHTML = '<button style="position:fixed;left:40%;width:20%;bottom:0;height:80px"></button>';
  document.body.append(footer);
  prefs.nativePet = true;
  const overview = studyPet(false);
  overview.restore({kind:"bird",fraction:.5,height:80});
  const scene = overview.previewState();
  overview.suspend();
  footer.remove();
  const dialog = document.createElement("dialog");
  dialog.id = "preferences";
  dialog.style.cssText = "width:80vw;height:90vh";
  document.body.append(dialog);
  dialog.showModal();
  const preview = studyPet(false,{suspended:true});
  preview.previewReview(dialog,scene,false);
  dialog.dispatchEvent(new ToggleEvent("toggle",{newState:"open"}));
  step(120);
  const closing = preview.previewState();
  check(closing.pose.animation.motion.mode==="rest" && closing.pose.height===80,
    "Settings disturbed a bird perched on the overview footer");
  preview.endPreview();
  dialog.remove();
  document.body.append(footer);
  overview.resumeScene(closing);
  step(160);
  check(overview.pose().animation.motion.mode==="rest" && overview.pose().height===80 &&
    !host().hasAttribute("data-stunned"),"Closing Settings knocked the bird off its perch");
  overview.suspend();
  footer.remove();
  document.querySelectorAll("[data-ba-pet]").forEach(el => el.remove());
  delete prefs.nativePet;
}

// Regression checks for stunned motion, wrapped footers, and button-to-button transitions.
{
  const savedPet = prefs.pet, savedSize = prefs.petSize, savedShow = prefs.showPet, savedPages = prefs.petPages;
  let scene, footer;
  try {
    prefs.pet = "bird";
    prefs.petSize = "small";
    prefs.showPet = true;
    prefs.petPages = "all";

    // 1. Landing in a gap between footer buttons while stunned must wait before walking.
    footer = document.createElement("footer");
    footer.id = "ba-finished-actions";
    footer.innerHTML =
      '<button style="position:fixed;left:478px;width:72px;bottom:0;height:52px">Options</button>' +
      '<button style="position:fixed;left:572px;width:113px;bottom:0;height:52px">Custom Study</button>' +
      '<button style="position:fixed;left:707px;width:95px;bottom:0;height:52px">Description</button>';
    document.body.append(footer);
    scene = studyPet(false);
    scene.restore({kind:"bird", fraction:561/innerWidth, height:80});
    const falling = scene.pose();
    falling.animation.motion = {mode:"fall", vx:0, vy:0, start:falling.animation.last};
    falling.animation.stunned = falling.animation.last + 1.2;
    scene.restore(falling);
    for (let i=0;i<25;i++) {
      step(25);
      check(!(host().dataset.motion === "walk" && host().hasAttribute("data-stunned")),
        "Stunned bird walked with spinning stars");
    }
    check(host().dataset.motion === "rest" && host().dataset.pose === "stunned" &&
      host().hasAttribute("data-stunned"), "Bird should rest dizzy in gap until stun finishes");
    for (let i=0;i<30 && host().hasAttribute("data-stunned");i++) step(40);
    step(40);
    check(!host().hasAttribute("data-stunned") && host().dataset.motion === "walk",
      "Bird should walk smoothly to the nearest button once stun ends");
    // 2. A short rest() while stunned must not start roaming with stars.
    const restingStun = scene.pose();
    restingStun.animation.motion = {mode:"rest", until:restingStun.animation.last + .2};
    restingStun.animation.stunned = restingStun.animation.last + 1.0;
    scene.restore(restingStun);
    step(300);
    check(host().dataset.motion === "rest" && host().hasAttribute("data-stunned"),
      "Rest timer expiring during stun must not trigger roaming");
    // 3. Restoring without animation clears stale stunned state.
    scene.restore({kind:"bird", fraction:.15, height:0});
    step(40);
    check(!host().hasAttribute("data-stunned") && host().dataset.pose === "rest",
      "Non-animated restore must clear stale stunned state");
    scene.suspend();
    host()?.remove();

    // 4. Transitioning from a shorter review button onto a taller (e.g. wrapped) footer
    //    must ride up smoothly without bumping, and wrapped buttons must bound the whole cluster.
    const review = studyPet(true);
    review.buttons(innerWidth, 47, [582, 698]);
    review.restore({kind:"bird", fraction:640/innerWidth, height:47});
    step(40);
    const reviewScene = review.previewState(false);
    check(reviewScene.pose.onButton === true && reviewScene.pose.perched === false,
      "Grounded review pet should carry onButton without perched Study Now bump");
    review.suspend();
    host()?.remove();
    footer.innerHTML =
      '<button style="position:fixed;left:420px;width:90px;bottom:40px;height:36px">Options</button>' +
      '<button style="position:fixed;left:530px;width:140px;bottom:40px;height:36px">Custom Study</button>' +
      '<button style="position:fixed;left:490px;width:110px;bottom:0;height:36px">Description</button>';
    const finished = studyPet(false, {suspended:true});
    finished.resumeScene(reviewScene);
    step(40);
    check(host().dataset.motion !== "bump" && !host().hasAttribute("data-stunned") &&
      Math.abs(finished.pose().height - 76) < 2,
      "Pet standing on shorter review button should ride onto wrapped finished footer without stars");
    finished.suspend();
    host()?.remove();
    // A floor pet under the wider top row of a wrapped footer must still bump.
    const floorReview = studyPet(true);
    floorReview.buttons(innerWidth, 47, [500, 580]);
    floorReview.restore({kind:"bird", fraction:650/innerWidth, height:0});
    step(40);
    const floorScene = floorReview.previewState(false);
    check(floorScene.pose.height === 0 && !floorScene.pose.onButton,
      "Floor pet clear of narrow review buttons must stay on floor");
    floorReview.suspend();
    host()?.remove();
    const wrappedHit = studyPet(false, {suspended:true});
    wrappedHit.resumeScene(floorScene);
    step(20);
    check(host().dataset.motion === "bump",
      "Wrapped footer bounds must cover the full width of the top row");
    wrappedHit.suspend();
    host()?.remove();

    // 5. Perched on a native overview footer button outside Show Answer falls gently instead of bumping.
    const ov = studyPet(false);
    ov.restore({kind:"bird", fraction:500/innerWidth, height:76});
    step(40);
    const ovScene = ov.previewState(false);
    check(ovScene.pose.perched === false && ovScene.pose.onButton === true,
      "Footer button perch should not force Study Now bump");
    ov.suspend();
    host()?.remove();
    const nextReview = studyPet(true, {suspended:true});
    nextReview.buttons(innerWidth, 47, [582, 698]);
    nextReview.resumeScene(ovScene);
    step(40);
    check(host().dataset.motion === "fall" && !host().hasAttribute("data-stunned"),
      "Footer perch outside Show Answer should drop gently without stars");
    nextReview.suspend();
    host()?.remove();
    footer.remove();

    // 6. Perched on deckStudy [data-start] still sets perched=true so entering review bumps.
    const studyBtn = document.createElement("div");
    studyBtn.className = "deckStudy";
    studyBtn.innerHTML = '<button data-start="auto" style="position:fixed;left:580px;width:120px;bottom:0;height:80px">Study Now</button>';
    document.body.append(studyBtn);
    const dash = studyPet(false);
    dash.restore({kind:"bird", fraction:640/innerWidth, height:80});
    step(40);
    const dashScene = dash.previewState(false);
    check(dashScene.pose.perched === true, "Study Now perch must remain marked perched");
    dash.suspend();
    studyBtn.remove();
    host()?.remove();
  } finally {
    footer?.remove();
    document.querySelector(".deckStudy")?.remove();
    prefs.pet = savedPet;
    prefs.petSize = savedSize;
    prefs.showPet = savedShow;
    prefs.petPages = savedPages;
    scene?.suspend();
    host()?.remove();
  }
}
// Follow autonomous bird behaviour through a whole approach and return.
{
  prefs.pet = "bird";
  random = .5;
  const scene = studyPet(true);
  scene.buttons(1280,80,[530,750]);
  const bird = host();
  const bounds = () => bird.getBoundingClientRect();
  const state = () => scene.pose().animation.motion;
  scene.restore({kind:"bird",fraction:.68});
  step(6000);
  check(state().mode==="walk","Bird always flew instead of walking");
  const start = bounds().left;
  for (let i=0;i<6;i++) step(40);
  check(start-bounds().left>7 && start-bounds().left<8 && bounds().bottom===innerHeight,
    "Bird should ease into a relaxed pace along the floor");
  const feet = frame => petPixels("bird","walk",frame).slice(27).join("");
  check(feet(2)!==feet(9),"Walking bird slid on stationary feet");
  const upperBody = frame => petPixels("bird","walk",frame).slice(0,24).join("");
  for (let frame=1;frame<14;frame++)
    check(upperBody(frame)===upperBody(0),"Bird's head or body bobbed during a step");
  for (const height of [80,0]) {
    let jumped = false;
    for (let i=0;i<240 && state().mode!=="rest";i++) {
      step(16);
      jumped ||= state().mode==="hop";
      if (bounds().bottom>innerHeight-79) check(bounds().left>=749,"Bird cut through Show Answer");
    }
    check(jumped && state().mode==="rest" && Math.abs(scene.pose().height-height)<1,
      "Bird missed its landing at height "+height);
    step(6000);
  }
  check(state().mode==="walk" && scene.pose().facing===1,"Bird bounced straight back onto the button");

  random = .1;
  scene.restore({kind:"bird",fraction:.8});
  step(6000);
  const route = state();
  check(route.bankAt && route.cruise>innerHeight-260,"Expected a low turning flight");
  step(route.duration*route.bankAt*1000-60);
  check(bird.dataset.pose==="bank" && scene.pose().facing===-1,"Missing bank into turn");
  const saved = JSON.parse(JSON.stringify(scene.pose()));
  step(240);
  const after = scene.pose();
  scene.restore(saved);
  check(after.flying && after.facing===1 && after.height>80 && after.fraction>saved.fraction &&
    scene.pose().fraction===after.fraction && scene.pose().facing===1,"Lost turn during handoff");
  step(5000);
  check(state().mode==="rest" && scene.pose().height===80,"Turn didn't finish on the perch");

  // An excursion can use the floor only when the bird isn't on the row.
  const excursion = (fraction,height,roll) => {
    random = roll;
    scene.restore({kind:"bird",fraction,height});
    const saved = scene.pose();
    saved.animation.nextTrip = saved.animation.last;
    scene.restore(saved);
    step(6000);
  };
  excursion(.5,80,.05);
  check(state().mode==="fly","A perched bird walked through Show Answer");
  excursion(.85,0,.2);
  check(state().mode==="fly","Walk probability exceeded one in five");
  excursion(.85,0,.199);
  check(state().leaving && bird.dataset.pose==="walk" && scene.pose().facing===1,
    "Bird should walk to the right without crossing the row");
  for (let i=0;i<100 && state().mode!=="away";i++) {
    step(50);
    check(scene.pose().height===0,"Walking bird left the floor");
  }
  check(state().mode==="away" && scene.pose().fraction>1,"Walking bird didn't reach the edge");
  step(5500);
  check(state().mode==="fly","Walking bird didn't return after its excursion");

  random = .5;
  scene.restore({kind:"bird",fraction:.17});
  step(6000);
  step(40); step(40); step(40); step(40);
  for (let i=0;i<45;i++) {
    const before = bounds().left;
    step(40);
    check(Math.abs(bounds().left-before-58*.75*.04)<.01,
      "Bird's walking speed changed mid-stride");
  }
  scene.suspend();
  bird.remove();
}
// A manual walk-off keeps its direction and stride across a page change.
{
  random = .1;
  const scene = studyPet(true);
  scene.buttons(1280,80,[530,750]);
  scene.restore({kind:"bird",fraction:.15});
  prefs.showPet = false;
  scene.refresh();
  for (let i=0;i<8;i++) step(40);
  const saved = scene.previewState();
  const exit = saved.departures[0];
  check(exit.animation.motion.leaving && !exit.flying && exit.fraction<.15 &&
    exit.animation.motion.speed===58*.75*1.25,"Expected a slightly faster walk off the left edge");
  scene.suspend();
  document.querySelector("[data-ba-pet=bird]").remove();
  random = .9;
  const next = studyPet(false,{suspended:true});
  next.resumeScene(JSON.parse(JSON.stringify(saved)));
  step(40);
  const continued = next.previewState().departures[0];
  check(!continued.flying && continued.fraction<exit.fraction &&
    continued.animation.distance>exit.animation.distance,"Walking departure restarted on handoff");
  for (let i=0;i<120 && next.previewState().departures.length;i++) step(40);
  check(!document.querySelector("[data-ba-pet=bird]"),"Retiring bird did not finish walking off");
  next.suspend();
  prefs.showPet = true;
}
prefs.pet = "cat";
random = .5;
const pet = studyPet(true);
const mode = () => host().dataset.motion;
const pose = () => host().dataset.pose;
const place = (fraction=.82,height=0) => {
  pet.restore({kind:prefs.pet,fraction,height});
  step(10);
};
const later = ms => { for (let i=0;i<ms;i+=40) step(40); };
const event = (name, x=200) => host().dispatchEvent(new PointerEvent(name,
  {clientX:x,clientY:100,bubbles:true,cancelable:true}));
const tilt = () => {
  const matrix = new DOMMatrix(getComputedStyle(host().shadowRoot.querySelector("canvas")).transform);
  return Math.abs(Math.atan2(matrix.b, matrix.a) * 180/Math.PI) % 180;
};
const menuBox = () => host().shadowRoot.querySelector(".dropmenu").getBoundingClientRect();
function checkMenuAnchor() {
  const box = menuBox();
  check(Math.abs(host().getBoundingClientRect().bottom-box.bottom-37)<1,
    "Menu lost its vertical offset during descent");
  check(box.left>=8 && box.right<=1272 && box.top>=8 && box.bottom<=innerHeight-8,
    "Menu moved outside viewport");
}
// Compare the resumed sprite with uninterrupted playback after 120 ms of
// loading and a different time origin in the destination WebEngine document.
function checkHandoff() {
  const saved = JSON.parse(JSON.stringify(pet.pose()));
  const pixels = () => host().shadowRoot.querySelector("canvas").toDataURL();
  later(120);
  const expected = pet.pose(), frame = pixels();
  performance.timeOrigin = (performance.timeOrigin || 0)+1000;
  time -= 1000;
  pet.restore(saved);
  const actual = pet.pose();
  check(actual.animation.motion.mode === expected.animation.motion.mode &&
    Math.abs(actual.fraction-expected.fraction)<.0001 && Math.abs(actual.height-expected.height)<.1 &&
    Math.abs(actual.animation.distance-expected.animation.distance)<.01 && pixels()===frame,
    saved.animation.motion.mode+" lost its position or animation phase on handoff");
}
try {
  pet.buttons(1280,80,[530,750]);
  place();
  step(19000);
  check(mode()==="chest","Expected a wash during idle time");
  checkHandoff();
  step(3000);
  place();
  step(100000);
  check(mode()==="dig","Expected digging outside rating area");
  checkHandoff();
  pet.buttons(1280,80,[390,507,517,635,645,763,773,890]);
  step(300);
  check(mode()==="dig","Rating controls should not interrupt digging");
  pet.buttons(760,80,[270,490]);
  step(80);
  check(mode()==="bump" && pose()==="brace" && !host().hasAttribute("data-stunned"),"Expected a beat before impact");
  const before = pet.pose().fraction;
  step(80);
  check(pet.pose().fraction===before,"Pet moved before contact");
  step(130);
  check(pose()==="bump" && host().hasAttribute("data-stunned"),"Lookup should interrupt digging");
  check((pet.pose().fraction-before)*pet.pose().facing<0,"Impact must push the pet backwards");
  pet.buttons(1280,80,[530,750]);
  later(1600);
  place();
  step(160000);
  check(mode()==="dig","Expected second dig");
  step(2600);
  check(mode()==="away","Digging should take the pet offscreen");
  step(3400);
  check(mode()==="away","Returned too soon");
  step(150);
  check(mode()==="walk","Expected a side entrance");
  checkHandoff();
  for (const kind of ["cat","dog"]) {
    for (const [roll, expected, sign] of [[.1,"walk",1],[.5,"walk",-1],[.9,"emerge",0]]) {
      prefs.pet = kind;
      pet.refresh();
      pet.restore({kind, fraction:.5, height:0, away:.1});
      random = roll;
      step(150);
      check(mode()===expected, kind+" comeBack should "+expected+" at "+roll+", got "+mode());
      if (sign) check((sign < 0 ? pet.pose().fraction > 1 : pet.pose().fraction < 0) && pet.pose().facing === sign,
        kind+" comeBack side mismatch at "+roll);
    }
  }
  prefs.pet = "cat";
  random = .5;
  pet.refresh();

  for (const side of [-1,1]) {
    place(side < 0 ? .08 : .92);
    const jump = pet.pose();
    jump.facing = side;
    jump.animation.motion = {mode:"coil",start:jump.animation.last,wall:side<0 ? 29 : 1251};
    pet.restore(jump);
    step(250);
    step(750);
    check(mode()==="grip" && pet.pose().facing===side,"Cat failed to catch the wall");
    const pixels = petPixels("cat","grip",2,false,4);
    check(pixels.slice(0,8).every(row=>row[30]===".") &&
      pixels.slice(15,23).some(row=>row[30]!==".") && pixels.slice(23).some(row=>row[30]!=="."),
      "Cat must brace compact front and hind paws against wall without long upper arms");
    step(2400);
    check(mode()==="land","Cat must slide to the floor");
  }

  // A fast flick, including a duplicate final sample, must retain momentum.
  place(.2,400);
  const animal = host();
  animal.setPointerCapture = () => {};
  event("pointerdown",250);
  step(40);
  event("pointermove",297);
  step(10);
  event("pointermove",297);
  const released = pet.pose().fraction;
  event("lostpointercapture",297);
  step(40);
  check(mode()==="fall" && pet.pose().fraction > released+.018,"Flick lost momentum");
  checkHandoff();
  const thrown = pet.pose();
  step(85);
  const afterSlowFrame = pet.pose();
  pet.restore(thrown);
  check(Math.abs(pet.pose().fraction-afterSlowFrame.fraction)<.0001 &&
    Math.abs(pet.pose().height-afterSlowFrame.height)<.1,
    "A slow frame and a page handoff must advance the throw equally");
  later(1600);
  check(mode()==="rest","Flick failed to settle");

  for (const kind of ["cat","dog","bird"]) {
    prefs.pet = kind;
    pet.refresh();
    place(.57,80);
    const perched = pet.pose();
    perched.animation.nextWash = perched.animation.last+30;
    pet.restore(perched);
    step(8500);
    check(mode()==="hop" && pose()==="brace",kind+" should prepare to jump down, got "+mode());
    step(170);
    check(pose()===(kind==="bird" ? "flutterDown" : "spring"),kind+" takeoff");
    let sawReach = false;
    for (let i=0;i<55 && mode()==="hop";i++) {
      step(16);
      sawReach ||= pose()==="reachDown";
      if (pet.pose().height < 79) check(pet.pose().fraction*1280>=779,kind+" cut through button");
    }
    check(mode()==="land" && (kind==="bird" || sawReach),kind+" should cushion landing");
    step(250);
    check(mode()==="rest" && pet.pose().height===0,kind+" failed to settle on floor");
    place();
    event("pointermove",150);
    event("pointermove",172);
    event("pointermove",151);
    step(50);
    check(mode()==="pat",kind+" failed to recognise petting");
    const fx = host().shadowRoot.querySelector(".fx");
    const hasHeart = () => fx.getContext("2d").getImageData(0,0,48,48).data.some(v => v);
    check(!hasHeart(),kind+" petting heart appeared immediately");
    step(330);
    check(hasHeart(),kind+" missing delayed petting heart");
    step(920);
    check(mode()==="pat","Petting ended abruptly");
    step(950);
    check(mode()==="rest","Pet did not settle");
    place(.2,340);
    event("contextmenu");
    const top = menuBox().top;
    step(80);
    check(mode()==="thinkDrop" && (kind==="bird" ? pose()==="flutter" : pose()==="fall"),kind+" menu descent");
    step(250);
    check(menuBox().top>top+20,kind+" menu stayed at the click position");
    checkMenuAnchor();
    step(1700);
    checkMenuAnchor();
    check(mode()==="think" && Math.abs(host().getBoundingClientRect().bottom-innerHeight)<1,"Menu should settle");
    const start = pet.pose().fraction;
    step(7000);
    check(mode()==="think" && pet.pose().fraction===start,"Thinking should stop roaming");
    window.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));
    step(50);
    check(mode()==="rest","Escape should dismiss menu");
    host().setPointerCapture = () => {};
    place(.2,410);
    event("pointerdown",250);
    step(40);
    event("pointermove",312);
    step(10);
    check(tilt()<=19.1,kind+" excessive drag sway");
    event("lostpointercapture",312);
    for (let i=0;i<6;i++) {
      step(32);
      check(tilt()<=(kind==="bird" ? 32.1 : 23.1),kind+" excessive throw rotation");
    }
  }
  place(.5,390);
  event("contextmenu");
  step(490);
  checkMenuAnchor();
  step(950);
  checkMenuAnchor();
  check(mode()==="think" && pet.pose().height===80,"Bird must settle on button with menu");
  window.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));
  place();
  event("dblclick");
  step(120);
  check(mode()==="fly","Grounded double-click should launch the bird");
  window.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));
  place();
  event("click");
  step(100);
  event("click");
  step(120);
  check(mode()==="fly","Two consecutive WebEngine clicks should also launch the bird");
  window.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));
  place(.2,410);
  step(120);
  check(mode()==="fall" && pet.pose().fraction>.202 && pet.pose().height>400,
    "A gentle drop should drift sideways and ease into the descent");
  later(220);
  check(mode()==="fly","Bird did not recover");
  checkHandoff();
  // Compare adjacent frames across the throw-to-glide handoff in both directions.
  host().setPointerCapture = () => {};
  for (const sign of [-1,1]) {
    place(sign > 0 ? .15 : .85,410);
    event("pointerdown",500);
    step(40);
    event("pointermove",500+sign*48);
    event("lostpointercapture",500+sign*48);
    for (let i=0;i<14;i++) step(16);
    const position = () => sign*pet.pose().fraction*1280;
    const a = position();
    step(16);
    const b = position();
    step(16);
    const c = position();
    step(16);
    const d = position();
    check(mode()==="fly" && b-a>14 && c-b>(b-a)*.9 && d-c>(c-b)*.9,
      "Bird lost horizontal speed at recovery");
  }
  place();
  for (let i=0;i<8;i++) pet.rate(3);
  step(30);
  check(pose()==="hearts","Strong positive reaction missing");
  step(3000);
  for (let i=0;i<5;i++) pet.rate(1);
  step(30);
  check(mode()==="rest","Reaction cooldown failed");
  step(32000);
  place();
  pet.rate(1);
  step(30);
  check(pose()==="slump","Strong negative reaction missing");
  // Let the earlier ground pets finish walking off at their new pace.
  later(12000);
  // Rapid re-selection cancels departures without duplicating sprites.
  const bird = host();
  prefs.pet = "dog";
  pet.refresh();
  step(40);
  check(bird.isConnected && bird.dataset.motion==="fly","The outgoing bird should fly away");
  place(.82);
  const dog = host();
  random = .9;
  prefs.pet = "cat";
  pet.refresh();
  const cat = host();
  step(80);
  check(dog.dataset.motion==="run" && mode()==="emerge","Depart and enter together");
  const pace = pet.previewState().departures.find(p => p.kind==="dog").animation.motion.speed;
  check(Math.abs(pace-58*.84*1.25)<.01 && dog.dataset.pose==="walk","Dog should leave at a brisk walk");
  prefs.pet = "dog";
  pet.refresh();
  step(50);
  check(host()===dog && mode()==="rest" && cat.dataset.motion==="emerge","Reuse dog, finish cat entrance");
  later(1900);
  check(cat.dataset.motion==="run","Finish emerging before running off");
  later(11000);
  check(!cat.isConnected && !bird.isConnected,"Retiring animals must be cleaned up");
  random = .5;
  place(.5);
  prefs.pet = "bird";
  pet.refresh();
  step(100);
  check(dog.dataset.motion==="hop","Jump down before leaving");
  later(750);
  check(dog.dataset.motion==="run","Expected a brisk walk after landing");
  prefs.pet = "dog";
  pet.refresh();
  place(.82);
  random = .1;
  prefs.showPet = false;
  pet.refresh();
  step(300);
  check(dog.dataset.motion==="dig" && !host(),"Removal can dig away");
  later(6000);
  check(!document.querySelector("[data-ba-pet]"),"Animals remained after removal");
  prefs.pet = "bird";
  prefs.showPet = true;
  pet.refresh();
  random = .25;
  place(.22);
  step(76000);
  check(mode()==="fly","Expected an occasional excursion");
  check(pet.pose().animation.motion.cruise>innerHeight-150,"Ground exit climbed too high");
  random = .1;
  step(4000);
  check(mode()==="away" && pet.pose().fraction<0,"Bird should exit to the left");
  const away = pet.pose();
  pet.restore(away);
  random = .9;
  step(2500);
  check(mode()==="fly" && pet.pose().fraction>1,"Bird should be able to return from the opposite side");
  step(10000);
  check(mode()==="rest" && pet.pose().fraction<.92,"Bird should land inland");
  step(125000);
  step(4000);
  check(mode()==="away" && pet.pose().fraction>1,"Expected a right-side exit");
  prefs.showPet = false;
  pet.refresh();
  later(5000);
  check(!document.querySelector("[data-ba-pet]"),"Removed bird came back from offscreen");

  // Changing "show on pages" departs first, and only re-enters after finishing.
  prefs.showPet = true;
  prefs.petPages = "all";
  for (const [kind, departMode, enterMode, pick] of [["dog","dig","walk",.1], ["cat","run","emerge",.9], ["bird","fly","fly",.5]]) {
    random = pick;
    prefs.pet = kind;
    pet.refresh();
    place(.82);
    const outgoing = host();
    prefs.petPages = "other";
    pet.refresh();
    step(40);
    check(!host() && outgoing.isConnected && outgoing.dataset.motion === departMode,
      kind + " should " + departMode + " when hidden by petPages, got " + outgoing.dataset.motion);
    const exit = pet.previewState().departures[0].animation.motion;
    if (kind==="cat") check(Math.abs(exit.speed-58*.72*1.25)<.01,"Cat left too fast");
    if (kind==="bird") check(exit.duration>1.2 && exit.duration<1.6,"Bird exit pace");
    prefs.petPages = "all";
    pet.refresh();
    step(40);
    check(!host() && outgoing.isConnected && outgoing.dataset.motion === departMode,
      kind + " should finish departing before re-entering");
    for (let i=0;i<150 && outgoing.isConnected;i++) step(40);
    check(!outgoing.isConnected, kind + " departure should finish");
    check(!host() && timeoutDelay >= 500 && timeoutDelay <= 1500,
      kind + " should wait 0.5-1.5s before coming back, got " + timeoutDelay);
    for (let i=0;i<40 && !host();i++) step(40);
    check(host()?.dataset.baPet === kind && mode() === enterMode,
      kind + " should enter after return delay, got " + host()?.dataset.motion);
    // Switching back to "other" mid-departure cancels the return.
    place(.82);
    const cancelled = host();
    prefs.petPages = "other";
    pet.refresh();
    step(40);
    prefs.petPages = "all";
    pet.refresh();
    prefs.petPages = "other";
    pet.refresh();
    later(5500);
    check(!cancelled.isConnected && !document.querySelector("[data-ba-pet]"),
      kind + " should not return after switching back to other");
    prefs.petPages = "all";
  }

  // Entering the study page when petPages === "other" departs with an animation.
  random = .1;
  prefs.pet = "dog";
  prefs.petPages = "other";
  const navPet = studyPet(false);
  try {
    navPet.restore({kind:"dog", fraction:.82, height:0});
    step(10);
    const leaving = host();
    check(leaving?.dataset.baPet === "dog", "Pet should exist before entering study");
    navPet.review(true);
    step(40);
    check(!host() && leaving.isConnected && leaving.dataset.motion === "dig",
      "Entering study with petPages=other should animate departure, got " + leaving.dataset.motion);
    for (let i=0;i<100 && leaving.isConnected;i++) step(40);
    check(!leaving.isConnected && !document.querySelector("[data-ba-pet=dog]"),
      "Pet should be gone after study-entry departure completes");
    navPet.suspend();
  } finally {
    navPet.suspend();
  }
  prefs.petPages = "all";

  // Settings opened over a study page obeys petPages === "other" and preserves pageExit departures.
  const overlayDialog = document.createElement("div");
  overlayDialog.showPopover = () => {};
  document.body.append(overlayDialog);
  const beforeOverlay = new Set(document.querySelectorAll("[data-ba-pet]"));
  const overlay = studyPet(false);
  try {
    random = .1;
    prefs.pet = "dog";
    prefs.petPages = "other";
    overlay.previewReview(overlayDialog, {}, true);
    check(!overlayDialog.querySelector("[data-ba-pet]"),
      "Pet should stay hidden in settings over a study page when petPages is other");
    prefs.petPages = "all";
    overlay.refresh();
    step(40);
    const shown = overlayDialog.querySelector("#ba-pet");
    check(shown?.dataset.baPet === "dog", "Pet should appear when switching petPages to all in settings");
    overlay.restore({kind:"dog", fraction:.82, height:0});
    step(10);
    prefs.petPages = "other";
    overlay.refresh();
    step(40);
    const saved = overlay.previewState();
    check(saved.departures.length === 1 && saved.departures[0].pageExit === true &&
      overlayDialog.querySelector("[data-ba-pet=dog]").dataset.motion === "dig",
      "Settings over study page should record pageExit departure");
    prefs.petPages = "all";
    overlay.refresh();
    const stillExiting = overlay.previewState();
    check(!stillExiting.pose && stillExiting.departures[0]?.pageExit === true,
      "Switching back to all should keep the pageExit departure until finished");
    overlay.endPreview();
    pet.resumeScene(stillExiting);
    step(40);
    check(!host() && document.querySelector("[data-ba-pet=dog]")?.dataset.motion === "dig",
      "Resumed study page should finish the pageExit departure before re-entering");
    for (let i=0;i<100 && document.querySelector("[data-ba-pet=dog]");i++) step(40);
    check(!host(), "Resumed study page should wait before returning after departure");
    for (let i=0;i<40 && !host();i++) step(40);
    check(host()?.dataset.baPet === "dog" && mode() === "walk",
      "Resumed study page should walk back in after departure and delay");
    // A pending returnIn delay survives resumeScene handoff.
    prefs.showPet = false;
    pet.resumeScene({});
    prefs.showPet = true;
    pet.resumeScene({pose:null, departures:[], returnIn:750});
    check(!host() && timeoutDelay === 750, "Should keep handed-off returnIn delay, got " + timeoutDelay);
    step(750);
    check(host()?.dataset.baPet === "dog" && mode() === "walk",
      "Should walk back in after handed-off returnIn elapses");
  } finally {
    overlay.endPreview();
    for (const el of document.querySelectorAll("[data-ba-pet]")) {
      if (!beforeOverlay.has(el) && el !== host()) el.remove();
    }
    overlayDialog.remove();
  }

  prefs.showPet = prefs.petSpeech = true;
  random = .5;
  for (const kind of ["cat","dog","bird"]) {
    prefs.pet = kind;
    pet.refresh();
    place(.82);
    const bubble = host().shadowRoot.querySelector("span");
    const saved = pet.pose();
    if (kind === "bird") saved.animation.stunned = saved.animation.last+1.4;
    else saved.animation.motion = {mode:"wash",start:saved.animation.last,duration:1.4};
    pet.restore(saved);
    for (let i=0;i<5;i++) pet.rate(3);
    step(500);
    check(bubble.hidden && pose()===(kind==="bird" ? "stunned" : "wash"),kind+" interrupted");
    step(1000);
    step(40);
    check(!bubble.hidden && pose()==="wiggle" && bubble.textContent===petWords().lines[2],kind+" praise");
    const gap = host().getBoundingClientRect().bottom-bubble.getBoundingClientRect().bottom;
    check(gap>=50 && gap<=58,kind+" speech too far above head: "+gap);
    const canvas = host().shadowRoot.querySelector("canvas");
    for (const name of ["wiggle","cheer","hearts","confetti","purr","nuzzle"]) {
      const positive = pet.pose();
      positive.animation.motion = {mode:name==="purr" || name==="nuzzle" ? "pat" : "react",
        name, start:positive.animation.last, duration:2.8, stop:positive.animation.last+1};
      pet.restore(positive);
      for (let i=0;i<6;i++) {
        step(90);
        const matrix = new DOMMatrix(getComputedStyle(canvas).transform);
        check(!matrix.b && !matrix.c && !matrix.e && !matrix.f,kind+" bounced during "+name);
      }
    }
    step(3000);
    check(bubble.hidden,kind+" speech outlasted gesture");
    place();
    step(46000);
    place();
    for (let i=0;i<5;i++) pet.rate(1);
    step(40);
    check(!bubble.hidden && pose()==="slump" && bubble.textContent===petWords().lines[0],kind+" sympathy");
  }
} finally {
  prefs.showPet = false;
  pet.refresh();
  later(6000);
}

// The lip should never squeeze the entire horizontal trip into a few frames.
{
  const b = {ceiling:0,floor:innerHeight,buttons:[{}],left:530,right:750,top:innerHeight-80};
  for (const [from,to] of [[500,780],[780,500],[230,910]]) {
    const path = birdRoute(from,b.floor,to,b.floor,58,b,false);
    let prev = flightPoint(path,0);
    for (let i=1;i<=200;i++) {
      const point = flightPoint(path,i/200);
      check(Math.abs(point.x-prev.x)*200/path.duration<350,"Bird raced across the button");
      if (point.x>501 && point.x<779) check(point.y<=b.top,"Flight clipped the button");
      prev = point;
    }
  }
}
// Two visible media bands leave a single clear gap through the middle.
const card = document.createElement("section");
card.id = "qa";
document.body.append(card);
try {
  card.innerHTML = '<img style="position:fixed;left:45%;top:0;width:10%;height:280px">' +
    '<canvas style="position:fixed;left:45%;top:440px;width:10%;height:340px"></canvas>';
  const b = {ceiling:0, floor:innerHeight, top:innerHeight-80};
  random = .1;
  const path = birdRoute(150,b.floor,1100,b.floor,58,b,true);
  check(path.cruise>340 && path.cruise<440,"Bird did not choose the clear image gap");
  card.lastElementChild.remove();
  card.firstElementChild.style.visibility = "hidden";
  check(birdRoute(150,b.floor,1100,b.floor,58,b,true).cruise>b.floor-200,"Bird climbed too high with a clear route");
} finally {
  card.remove();
}

const panel = document.createElement("dialog");
panel.id = "ba-finder";
panel.style.cssText = "position:fixed;inset:0;margin:auto;width:65vw;height:65vh;padding:0";
document.body.append(panel);
try {
  panel.showModal();
  const b = {ceiling:0, floor:innerHeight};
  const path = birdRoute(90,b.floor,innerWidth-90,b.floor,58,b,false);
  const panels = birdPanels(58);
  check(panels.length>0,"Finder was not detected");
  for (let i=0;i<=100;i++) {
    const {x,y} = flightPoint(path,i/100);
    check(!birdOverlaps(panels,x,y),"Bird crossed the finder despite a clear route");
  }
} finally {
  panel.remove();
}

// Keep the pet menu adapted to theme, accent and light/dark mode across surfaces.
{
  const savedBa = document.documentElement.dataset.ba;
  const savedDesign = document.documentElement.dataset.baDesign;
  const savedPet = prefs.pet, savedSize = prefs.petSize, savedShow = prefs.showPet,
    savedPages = prefs.petPages, savedDesignPref = prefs.design, savedDarkPref = prefs.dark;
  const existingSwiss = document.getElementById("swiss");
  const holder = existingSwiss?.parentNode, nextSibling = existingSwiss?.nextSibling;
  const restoreDataset = () => {
    if (savedBa === undefined) delete document.documentElement.dataset.ba;
    else document.documentElement.dataset.ba = savedBa;
    if (savedDesign === undefined) delete document.documentElement.dataset.baDesign;
    else document.documentElement.dataset.baDesign = savedDesign;
  };
  let scene;
  try {
    existingSwiss?.remove();
    prefs.pet = "cat";
    prefs.petSize = "small";
    prefs.showPet = true;
    prefs.petPages = "all";
    prefs.design = "native";
    prefs.dark = true;
    document.documentElement.dataset.ba = "dark";
    document.documentElement.dataset.baDesign = "native";
    scene = studyPet(false);
    step(20);
    const actor = host();
    actor.oncontextmenu({preventDefault(){}, stopPropagation(){}});
    const menu = actor.shadowRoot.querySelector(".dropmenu");
    const selected = menu.querySelector("[aria-checked=true]");
    const group = menu.querySelector("[role=group]");
    check(getComputedStyle(menu).backgroundColor === "rgb(54, 54, 54)" &&
      getComputedStyle(menu).color === "rgb(252, 252, 252)" &&
      getComputedStyle(menu).borderTopColor === "rgb(72, 72, 72)" &&
      getComputedStyle(group).borderBottomColor === "rgb(72, 72, 72)" &&
      getComputedStyle(selected).color === "rgb(147, 197, 253)" &&
      getComputedStyle(selected).boxShadow.includes("rgb(96, 165, 250)"),
      "Native dark pet menu must use native dark colors and blue accent");
    // Live light/dark switch updates an already-open menu.
    document.documentElement.dataset.ba = "light";
    prefs.dark = false;
    scene.refresh();
    check(getComputedStyle(menu).backgroundColor === "rgb(255, 255, 255)" &&
      getComputedStyle(menu).color === "rgb(2, 2, 2)" &&
      getComputedStyle(group).borderBottomColor === "rgb(196, 196, 196)" &&
      getComputedStyle(selected).color === "rgb(29, 78, 216)" &&
      getComputedStyle(selected).boxShadow.includes("rgb(59, 130, 246)"),
      "Native light pet menu must update live when dark mode toggles");
    // Dashboard #swiss tokens (including Still monochrome and Swiss accents).
    const swiss = document.createElement("div");
    swiss.id = "swiss";
    swiss.dataset.design = "still";
    swiss.className = "dark";
    swiss.style.cssText = "--cardbg:#202020;--fg:#e2e2e2;--rule:#2f2f2f;--line:#3e3e3e;--tint:#292929;--hot:#dadada;--accent-text:#e2e2e2";
    document.body.append(swiss);
    scene.refresh();
    check(getComputedStyle(menu).backgroundColor === "rgb(32, 32, 32)" &&
      getComputedStyle(menu).borderTopColor === "rgb(47, 47, 47)" &&
      getComputedStyle(group).borderBottomColor === "rgb(47, 47, 47)" &&
      getComputedStyle(selected).color === "rgb(226, 226, 226)" &&
      getComputedStyle(selected).boxShadow.includes("rgb(218, 218, 218)"),
      "Still dark pet menu must use monochrome Still tokens and matching divider");
    swiss.dataset.design = "swiss";
    swiss.className = "";
    swiss.style.cssText = "--cardbg:#fffef9;--fg:#191a18;--line:#c9cac1;--tint:#eaeae2;--hot:#2685fa;--accent-text:#1164c6";
    scene.refresh();
    check(getComputedStyle(menu).backgroundColor === "rgb(255, 254, 249)" &&
      getComputedStyle(group).borderBottomColor === "rgb(201, 202, 193)" &&
      getComputedStyle(selected).color === "rgb(17, 100, 198)" &&
      getComputedStyle(selected).boxShadow.includes("rgb(38, 133, 250)"),
      "Swiss blue light pet menu must follow accent-text and hot tokens");
    swiss.remove();
  } finally {
    document.getElementById("swiss")?.remove();
    if (existingSwiss && holder) holder.insertBefore(existingSwiss, nextSibling);
    restoreDataset();
    prefs.pet = savedPet;
    prefs.petSize = savedSize;
    prefs.showPet = savedShow;
    prefs.petPages = savedPages;
    prefs.design = savedDesignPref;
    prefs.dark = savedDarkPref;
    scene?.suspend();
    host()?.remove();
  }
}

// Show the study pet on Edit and trigger confused stars when returning onto Show answer or rating buttons.
{
  const savedPet = prefs.pet, savedSize = prefs.petSize, savedShow = prefs.showPet, savedPages = prefs.petPages;
  let scene, dialog;
  try {
    prefs.pet = "cat";
    prefs.petSize = "small";
    prefs.showPet = true;
    prefs.petPages = "study";
    scene = studyPet(true);
    // 1. Centered Show answer button -> returning from Edit triggers bump + stunned stars.
    scene.buttons(innerWidth, 64, [innerWidth/2 - 110, innerWidth/2 + 110]);
    scene.resumeScene({
      pose: {kind: "cat", fraction: 0.5, height: 0, facing: 1},
      fromEdit: true
    });
    check(host()?.dataset.motion === "bump", "returning from Edit over Show answer must bump");
    step(200);
    check(host()?.hasAttribute("data-stunned"), "bumped pet over Show answer must show stunned stars");
    scene.suspend();
    host()?.remove();

    // 2. Again / Hard / Good / Easy button row -> returning from Edit triggers bump + stunned stars.
    scene = studyPet(true);
    scene.buttons(innerWidth, 64, [
      innerWidth/2 - 250, innerWidth/2 - 134,
      innerWidth/2 - 122, innerWidth/2 - 6,
      innerWidth/2 + 6, innerWidth/2 + 122,
      innerWidth/2 + 134, innerWidth/2 + 250
    ]);
    scene.resumeScene({
      pose: {kind: "cat", fraction: 0.5 + 180 / innerWidth, height: 0, facing: 1},
      fromEdit: true
    });
    check(host()?.dataset.motion === "bump", "returning from Edit over rating buttons must bump");
    step(200);
    check(host()?.hasAttribute("data-stunned"), "bumped pet over rating buttons must show stunned stars");
    scene.suspend();
    host()?.remove();

    // 3. Off to the side of the buttons -> calm, no bump or stars.
    scene = studyPet(true);
    scene.buttons(innerWidth, 64, [innerWidth/2 - 110, innerWidth/2 + 110]);
    scene.resumeScene({
      pose: {kind: "cat", fraction: 0.08, height: 0, facing: 1},
      fromEdit: true
    });
    check(host()?.dataset.motion !== "bump" && !host()?.hasAttribute("data-stunned"),
      "returning from Edit away from buttons must not bump");
    scene.suspend();
    host()?.remove();

    // 4. Bird flying high above buttons -> keeps flying, no bump.
    prefs.pet = "bird";
    scene = studyPet(true);
    scene.buttons(innerWidth, 64, [innerWidth/2 - 110, innerWidth/2 + 110]);
    scene.resumeScene({
      pose: {kind: "bird", fraction: 0.5, height: 220, facing: 1, flying: true},
      fromEdit: true
    });
    check(host()?.dataset.motion !== "bump" && !host()?.hasAttribute("data-stunned"),
      "bird flying high above buttons on Edit return must not bump");
    scene.suspend();
    host()?.remove();

    // 5. Mounted inside #studyEditor dialog with showPet enabled (dashboard WebView has nativePet false).
    const savedNative = prefs.nativePet;
    prefs.nativePet = false;
    prefs.pet = "cat";
    dialog = document.createElement("dialog");
    dialog.id = "studyEditor";
    document.body.append(dialog);
    dialog.showModal();
    scene = studyPet(false);
    scene.previewReview(dialog, {pose: {kind: "cat", fraction: 0.5, height: 0, facing: 1}}, true);
    check(host()?.parentNode === dialog, "pet must mount inside #studyEditor when enabled");
    scene.endPreview();
    prefs.nativePet = savedNative;
  } finally {
    dialog?.close();
    dialog?.remove();
    prefs.pet = savedPet;
    prefs.petSize = savedSize;
    prefs.showPet = savedShow;
    prefs.petPages = savedPages;
    scene?.suspend();
    host()?.remove();
  }
}
