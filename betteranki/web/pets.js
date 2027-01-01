// Shared by the dashboard, native reviewer and browser demo.
const petSizes = {small:58, regular:80, big:106};
function petWords() {
  const copy = {
    en: ["Study pet","Cat","Dog","Bird","Drag your pet to move it. It can hop or fly onto answer buttons.","Show on","All pages","Study page","Non-study pages","Let my pet talk","Occasional encouragement after you rate a card.","We’ll get it next time!","That was a tough one!","Nice work!","You made that look easy!"],
    it: ["Animaletto da studio","Gatto","Cane","Uccellino","Trascinalo per spostarlo. Può saltare o volare sui pulsanti di risposta.","Mostra su","Tutte le pagine","Pagina di studio","Pagine non di studio","Lascia che parli","Ogni tanto ti incoraggerà dopo una valutazione.","La prossima volta ce la facciamo!","Questa era tosta!","Ottimo lavoro!","L’hai fatta sembrare facile!"],
    es: ["Mascota de estudio","Gato","Perro","Pájaro","Arrastra tu mascota para moverla. Puede saltar o volar a los botones de respuesta.","Mostrar en","Todas las páginas","Página de estudio","Otras páginas","Dejar que hable","De vez en cuando te animará tras evaluar una tarjeta.","¡A la próxima lo logramos!","¡Esa era difícil!","¡Buen trabajo!","¡Lo hiciste parecer fácil!"],
    fr: ["Compagnon de révision","Chat","Chien","Oiseau","Fais-le glisser pour le déplacer. Il peut sauter ou voler sur les boutons de réponse.","Afficher sur","Toutes les pages","Page de révision","Hors révision","Le laisser parler","Il t’encouragera de temps en temps après une évaluation.","On y arrivera la prochaine fois !","Elle était difficile !","Bien joué !","Ça avait l’air facile !"],
    pt: ["Mascote de estudo","Gato","Cão","Pássaro","Arraste a mascote para movê-la. Ela pode saltar ou voar até os botões de resposta.","Mostrar em","Todas as páginas","Página de estudo","Outras páginas","Deixar a mascote falar","Às vezes ela dá uma palavra de incentivo após uma avaliação.","Na próxima a gente consegue!","Essa foi difícil!","Bom trabalho!","Até pareceu fácil!"],
    de: ["Lernbegleiter","Katze","Hund","Vogel","Ziehe dein Tier, um es zu bewegen. Es kann auf die Antworttasten springen oder fliegen.","Anzeigen auf","Allen Seiten","Lernseite","Außerhalb der Lernseite","Tier sprechen lassen","Gelegentlich bekommst du nach einer Bewertung Zuspruch.","Nächstes Mal schaffen wir das!","Die war knifflig!","Gut gemacht!","Das sah leicht aus!"],
    hu: ["Tanulótárs","Macska","Kutya","Madár","Húzással mozgathatod. A válaszgombokra ugorhat vagy repülhet.","Megjelenítés","Minden oldalon","Tanuláskor","Tanuláson kívül","Beszélhet","Néha bátorít egy kártya értékelése után.","Legközelebb sikerül!","Ez nehéz volt!","Szép munka!","Ez könnyen ment!"],
    pl: ["Zwierzak do nauki","Kot","Pies","Ptak","Przeciągnij zwierzaka, aby go przesunąć. Może wskoczyć lub wlecieć na przyciski odpowiedzi.","Widoczność","Wszystkie strony","Strona nauki","Poza nauką","Pozwól mu mówić","Co jakiś czas doda Ci otuchy po ocenie karty.","Następnym razem się uda!","To było trudne!","Dobra robota!","Poszło jak z płatka!"]
  };
  const [title,cat,dog,bird,help,pages,all,study,other,talk,talkTip,...lines] = copy[prefs.lang] || copy.en;
  const sizes = {
    en:["Size","Small","Regular","Big"], it:["Dimensione","Piccolo","Normale","Grande"],
    es:["Tamaño","Pequeño","Normal","Grande"], fr:["Taille","Petit","Normal","Grand"],
    pt:["Tamanho","Pequeno","Normal","Grande"], de:["Größe","Klein","Normal","Groß"],
    hu:["Méret","Kicsi","Normál","Nagy"], pl:["Rozmiar","Mały","Normalny","Duży"]
  };
  const [size,small,regular,big] = sizes[prefs.lang] || sizes.en;
  const remove = {en:"Remove",it:"Rimuovi",es:"Eliminar",fr:"Supprimer",pt:"Remover",de:"Entfernen",hu:"Eltávolítás",pl:"Usuń"}[prefs.lang] || "Remove";
  return {title,cat,dog,bird,remove,help,pages,all,study,other,talk,talkTip,lines,size,small,regular,big};
}

// Coordinates track the midpoint between the feet, in viewport pixels.
// The top navigation is a ceiling. Only the bottom action buttons form steps.
function petBounds(studying, preview, nativeBar) {
  const box = selector => document.querySelector(selector)?.getBoundingClientRect();
  // Keep the viewport and button edges from the same layout pass.
  const width = nativeBar?.width ?? box(".lookupPane")?.left ?? innerWidth;
  const ceiling = preview && preview.id !== "preferences"
    ? (preview.querySelector(":scope > .nav")?.getBoundingClientRect().bottom || 0)
    : box("#swiss:not(.nativeStudy) > .nav")?.bottom || 0;
  let buttons = [];
  if (nativeBar) {
    for (let i=0; i<nativeBar.edges.length; i+=2) {
      buttons.push({left:nativeBar.edges[i], right:nativeBar.edges[i+1],
        top:innerHeight-nativeBar.height});
    }
  } else if (!preview || studying || !preview.closest(".nativeStudy")) {
    const selector = studying ? ".webAnswers :is([data-rating],[data-reveal])"
      : ".deckStudy [data-start], #ba-native-deck-footer button, #ba-finished-actions button, .ba-native-bottom-bar button";
    buttons = [...document.querySelectorAll(selector)].map(el => el.getBoundingClientRect())
      .filter(rect => rect.width && rect.top < innerHeight && rect.top > ceiling);
  }
  const left = buttons.length ? Math.min(...buttons.map(r => r.left)) : undefined;
  const right = buttons.length ? Math.max(...buttons.map(r => r.right)) : undefined;
  const top = buttons.length ? Math.min(...buttons.map(r => r.top)) : undefined;
  return {width, ceiling, floor:innerHeight, buttons, left, right, top};
}

function normalDelay(min, max, mean, std) {
  const u = Math.max(1e-12, 1 - Math.random());
  const normal = Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * Math.random());
  return Math.max(min, Math.min(max, mean + std * normal));
}

// A selection owns one live instance per species. Retiring pets keep their
// existing canvas, position and animation clock until they reach an exit.
function studyPet(studying, {startup = false, suspended = false} = {}) {
  const baseStudying = studying;
  const stage = {studying, suspended};
  const pets = new Map();
  let active, initial = true;
  // Only delay the saved dashboard pet. Settings previews and review handoffs
  // take precedence, while background preference refreshes keep the same timer.
  let entrance = null, returnTimer = null, returnAt = 0, pendingRestore, pendingFromEdit = false;
  const savedKind = prefs.pet;
  let lastPetPages = prefs.petPages;
  if (startup && prefs.showPet && prefs.petPages !== "study") {
    const delay = normalDelay(500, 3000, 1750, 500);
    entrance = setTimeout(() => {
      entrance = null;
      refresh();
    }, delay);
  }
  function cancelReturn() {
    if (returnTimer !== null) {
      clearTimeout(returnTimer);
      returnTimer = null;
      returnAt = 0;
    }
  }
  function scheduleReturn(delay = normalDelay(500, 1500, 1000, 250)) {
    cancelReturn();
    returnAt = performance.now() + delay;
    returnTimer = setTimeout(() => {
      returnTimer = null;
      returnAt = 0;
      refresh();
    }, delay);
  }
  function notifyGone() {
    if (!stage.suspended && !pets.size && prefs.nativePet && !selection()) pycmd("better-pet:gone");
  }
  function finished(kind, hadPageExit = false) {
    pets.delete(kind);
    notifyGone();
    if (!stage.suspended && selection() && !active) {
      if (hadPageExit && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        if (returnTimer === null) scheduleReturn();
      } else {
        refresh();
      }
    }
  }
  function selection() {
    const allowed = prefs.petPages === "all" || prefs.petPages === (stage.studying ? "study" : "other");
    const preview = stage.preview && !(stage.studying && prefs.petPages === "other");
    return prefs.showPet && (allowed || preview) ? prefs.pet : null;
  }
  function refresh(departOnHide = false, deferEnter = false) {
    if (stage.suspended) return;
    const selected = selection();
    // The card and the controls load independently. Start in the measured
    // viewport so a new bird doesn't jump from a temporary floor or wall.
    if (selected && prefs.nativePet && stage.studying && !stage.nativeBar) return;
    if (entrance !== null) {
      if (selected === savedKind && !stage.preview && !stage.studying) return;
      clearTimeout(entrance);
      entrance = null;
      if (!selected && !pets.size) notifyGone();
    }
    const pagesChanged = prefs.petPages !== lastPetPages;
    lastPetPages = prefs.petPages;
    if (!selected) {
      cancelReturn();
      pendingRestore = undefined;
      pendingFromEdit = false;
    }
    if (active && active.kind !== selected) {
      const previous = active;
      active = null;
      const forPages = !selected && prefs.showPet && pagesChanged;
      if (selected || !prefs.showPet || pagesChanged || departOnHide) previous.depart(undefined, forPages);
      else previous.dispose();
    }
    if (!selected && prefs.showPet && !pagesChanged && !departOnHide) {
      for (const actor of pets.values()) if (!actor.departing) actor.dispose();
    }
    if (selected && !active) {
      const existing = pets.get(selected);
      if (!existing?.pageExit) {
        if (existing) {
          cancelReturn();
          active = existing;
          active.resume();
        } else if (returnTimer === null) {
          active = createPet(stage,selected,initial,finished,deferEnter);
          pets.set(selected,active);
          if (pendingRestore !== undefined) {
            const saved = pendingRestore;
            const fromEdit = pendingFromEdit;
            pendingRestore = undefined;
            pendingFromEdit = false;
            active.restore(saved, fromEdit);
          }
        }
      }
    }
    initial = false;
    for (const actor of pets.values()) actor.sync();
  }
  // Only the foreground document runs the scene. A retiring pet no longer
  // has an active ID, but its path and clock still belong to that scene.
  function resumeScene({pose, departures = [], returnIn = 0, fromEdit = false} = {}) {
    stage.suspended = true;
    cancelReturn();
    if (pose && entrance !== null) {
      clearTimeout(entrance);
      entrance = null;
    }
    const selected = selection();
    const exiting = new Map(departures.filter(p => p.kind !== selected || p.pageExit).map(p => [p.kind,p]));
    for (const actor of pets.values()) {
      if ((actor.kind !== selected || actor.pageExit) && !exiting.has(actor.kind)) actor.dispose();
    }
    active = pets.get(selected);
    if (active && (active.pageExit || exiting.has(active.kind))) active = null;
    if (active && active.departing) active.resume();
    for (const [kind,saved] of exiting) {
      const actor = pets.get(kind) || createPet(stage,kind,false,finished,true);
      pets.set(kind,actor);
      actor.depart(saved);
    }
    stage.suspended = false;
    lastPetPages = prefs.petPages;
    if (!pose && returnIn > 0 && selected && !active && !exiting.has(selected) &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      scheduleReturn(Math.min(1500, returnIn));
    }
    refresh(false, Boolean(pose));
    if (active) {
      pendingRestore = undefined;
      pendingFromEdit = false;
      active.restore(pose, fromEdit);
    } else if (pose) {
      pendingRestore = pose;
      pendingFromEdit = Boolean(fromEdit);
    }
    notifyGone();
  }
  refresh();
  return {
    refresh,
    scale(value) {
      prefs.uiScale = value;
      for (const actor of pets.values()) actor.sync();
    },
    rate(ease) { active?.rate(ease); },
    pose() { return active?.pose() ?? null; },
    previewState(forSettings = true) {
      // A review opened without a pet has no embedded button row yet.
      // Carry its sidebar boundary in case Settings enables the pet.
      let bar = stage.studying && prefs.nativePet && stage.nativeBar?.width !== innerWidth
        ? {width:innerWidth,height:0,edges:[]} : stage.nativeBar;
      // Settings runs in another document without the overview's footer.
      // Preserve its platforms just like the reviewer's answer buttons.
      if (forSettings && prefs.nativePet && !stage.studying && !bar) {
        const {width,floor,top,buttons} = petBounds(false);
        bar = {width,height:floor-(top ?? floor),edges:buttons.flatMap(b => [b.left,b.right])};
      }
      const departures = [...pets.values()].filter(actor => actor.departing).map(actor => actor.pose(true));
      const returnIn = returnTimer !== null ? Math.max(0, returnAt - performance.now()) : 0;
      return {pose:active?.pose(forSettings), departures, ...(returnIn > 0 ? {returnIn} : {}), height:bar?.height, edges:bar?.edges, width:bar?.width};
    },
    suspend() { stage.suspended = true; cancelReturn(); },
    resumeScene,
    previewReview(dialog, scene, isStudying = false) {
      stage.preview = dialog;
      stage.studying = Boolean(isStudying);
      const {height,edges,width} = scene || {};
      if (width>0 && height>=0 && Array.isArray(edges) && edges.every(Number.isFinite)) {
        // Settings spans the sidebar too. Keep reviewer-local CSS pixels.
        stage.nativeBar = {width,height,edges};
      }
      resumeScene(scene || {});
    },
    endPreview() {
      stage.suspended = true;
      cancelReturn();
      stage.nativeBar = stage.preview = null;
      stage.studying = baseStudying;
      // Detach from the closing dialog. The next scene supplies any exits
      // that are still in progress, so never replay a cached departure.
      for (const actor of pets.values()) {
        if (actor.departing) actor.dispose();
        else actor.sync();
      }
    },
    restore(saved) {
      if (entrance !== null && saved) {
        clearTimeout(entrance);
        entrance = null;
        refresh();
      }
      active?.restore(saved);
    },
    layout() { for (const actor of pets.values()) actor.layout(); },
    settings(dialog) {
      active?.closeMenu();
      stage.preview = dialog;
      refresh();
    },
    buttons(width,height,edges) {
      stage.nativeBar = {width,height,edges};
      if (!active && prefs.showPet) return refresh();
      for (const actor of pets.values()) actor.sync();
    },
    review(value) {
      active?.closeMenu();
      const entering = value && !stage.studying;
      if (entering) active?.beginReview();
      stage.studying = value;
      refresh(entering);
    }
  };
}

function createPet(stage,kind,initial,finished,deferEnter = false) {
  let {studying,preview,nativeBar} = stage;
  let departing = false, pageExit = false;

  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  // WebEngine documents have different time origins. Keep motion deadlines,
  // wing beats and sprite cycles on the same timeline across a page switch.
  const now = () => ((performance.timeOrigin ?? 0)+performance.now())/1000;
  const clamp = (n,low,high) => Math.max(low, Math.min(n,high));
  const between = (lo,hi) => lo + Math.random()*(hi-lo);
  function sound(cue) {
    if (!prefs.petSounds || !prefs.showPet) return;
    if (prefs.browser) petAudio.play([kind,cue]);
    else window.pycmd?.("better-pet-sound:"+kind+":"+cue);
  }
  let host, sprite, bubble, bounds, frame, timeout, speechTimer;
  let needsMeasure = true, resizing, paint, distance = 0;
  let size, half, x, y, facing, drag, motion, last, turn, visitWall;
  let uiScale = prefs.uiScale || 1;
  const petSize = () => (petSizes[prefs.petSize] || petSizes.small) / uiScale;
  let answers = 0, spoke = -Infinity, lastLine;
  let menu, strokes;
  let nextTrip, nextWash, stunned = 0, queuedBump = false;
  let streak = 0, rated = 0, reacted = -Infinity, reaction;
  const pick = list => list[Math.floor(Math.random()*list.length)];
  const sideOf = center => center < bounds.width/2 ? -1 : 1;
  const groundRoom = () => {
    // Reserve the entire four-rating row, even on a question with one button.
    const inset = Math.min(bounds.width*.15, Math.max(half+42, bounds.width*.12));
    const edge = Math.max(half+3,inset);
    const inner = Math.min(bounds.left ?? Infinity, bounds.width-(bounds.right ?? 0),
      bounds.width/2-(studying ? 250 : 120))-half-12;
    return {edge,inner};
  };

  function spawnPoint(side) {
    const {edge,inner} = groundRoom();
    if (inner < edge && bounds.buttons.length && !hasRoom(side)) return buttonCenter(nearest(bounds.width/2));
    const limit = side < 0 ? bounds.left : bounds.width-bounds.right;
    const spread = inner >= edge ? between(edge,inner) :
      Math.min(bounds.width*.2, Number.isFinite(limit) ? limit/2 : Infinity);
    return onScreen(side < 0 ? spread : bounds.width-spread);
  }
  const overRow = center => center+half > bounds.left && center-half < bounds.right;
  const support = center => overRow(center) ? bounds.top : bounds.floor;
  const onScreen = center => clamp(center,half,bounds.width-half);
  const ceiling = () => Math.min(bounds.floor, bounds.ceiling+size);
  const buttonCenter = button => (button.left+button.right)/2;
  const nearest = center => bounds.buttons.reduce((a,b) =>
    Math.abs(buttonCenter(a)-center) < Math.abs(buttonCenter(b)-center) ? a : b);
  const hasRoom = side => (side < 0 ? bounds.left : bounds.width-bounds.right) >= size+5;
  const measure = () => petBounds(studying,preview,nativeBar);

  function birdLanding(allowPerch = true) {
    const b = bounds, panels = birdPanels(size);
    const clear = center => !birdOverlaps(panels,center,support(center));
    const perches = b.buttons.map(buttonCenter).filter(clear);
    const far = center => Math.abs(center-x) > Math.min(3*size,b.width*.25);
    const choices = perches.filter(far);
    if (allowPerch && choices.length && Math.random()<.32) return pick(choices);
    // Sample the floor across its full width, leaving room for side controls.
    const inset = Math.min(b.width/2,Math.max(half+16,b.width*.085));
    const floor = Array.from({length:16}, (_,i) =>
      inset + (b.width-2*inset)*(i+Math.random())/16).filter(center => !overRow(center));
    const open = floor.filter(clear);
    // Keep to the same side of a tall dialog if neither a high nor a low
    // flight can get across it. Prefer travelling farther in open space.
    const reachable = open.filter(center => !panels.some(r =>
      r.top < ceiling()+10 && r.bottom > b.floor-10 &&
      ((x<r.left && center>r.right) || (x>r.right && center<r.left))));
    const distant = reachable.filter(far);
    if (distant.length) return pick(distant);
    if (reachable.length) return pick(reachable);
    if (open.length) return pick(open);
    if (perches.length) return pick(perches);
    return floor.length ? pick(floor) : buttonCenter(nearest(b.width/2));
  }

  function layout() {
    needsMeasure = true;
    if (!host || frame || stage.suspended) return;
    clearTimeout(timeout);
    frame = requestAnimationFrame(tick);
  }

  function rest(delay = kind === "bird" ? between(2.8,5.5) : between(4.5,8.5), recenter = false) {
    y = support(x);
    motion = {mode:"rest", until:now()+delay, ...(recenter ? {recenter:true} : {})};
  }

  function walk(target, leaving = false) {
    const speed = size*(kind === "dog" ? .84 : kind === "bird" ? .75 : .72);
    facing = Math.sign(target-x) || facing;
    motion = {mode:leaving ? "run" : "walk", target, speed:speed*(leaving ? 1.25 : 1), leaving};
    if (kind === "bird") {
      distance = 0;
      motion.walkTime = 0;
    }
  }

  function birdStep(m,dt) {
    // Ease into a steady pace. Slow down only at a stop, never mid-stride
    // or while crossing the screen edge.
    const ramp = .14;
    const travelled = t => m.speed*(t < ramp ? t*t/(2*ramp) : t-ramp/2);
    const before = travelled(m.walkTime);
    m.walkTime += dt;
    const step = travelled(m.walkTime)-before;
    const remaining = Math.abs(m.target-x);
    if (m.leaving || remaining >= m.speed*ramp/2+step) return step;
    const timeLeft = remaining < m.speed*ramp/2 ?
      Math.sqrt(2*ramp*remaining/m.speed) : remaining/m.speed+ramp/2;
    return Math.min(step,remaining-travelled(Math.max(0,timeLeft-dt)));
  }

  function fly(target, {leaving = false, velocity = 0, vy = 0, turnX} = {}) {
    const landing = leaving ? clamp(y,ceiling(),Math.max(ceiling(),bounds.floor-size*1.25)) : support(target);
    // Arrive already in flight so the new bird is visible during a short exit.
    const arriving = !leaving && (x <= 0 || x >= bounds.width);
    const route = birdRoute(x,y,target,landing,size,bounds,studying,
      {velocity:arriving ? 215 : velocity, leaving, vy, turnX});
    facing = Math.sign(target-x) || facing;
    motion = {...route, mode:"fly", start:now()};
  }

  function flightSpeed() {
    const t = clamp((now()-motion.start)/motion.duration,0,1);
    const next = flightPoint(motion,Math.min(1,t+.01/motion.duration));
    return (next.x-flightPoint(motion,t).x)/.01;
  }

  function panelOpened(event) {
    if (event.newState !== "open" || !event.target.matches(birdPanelSelector) ||
        reduced.matches || departing || menu || motion.leaving) return;
    const panels = birdPanels(size);
    if (["rest","walk"].includes(motion.mode) && (birdOverlaps(panels,x,y) ||
        motion.mode === "walk" && birdOverlaps(panels,motion.target,y))) {
      fly(birdLanding(false));
      layout();
    } else if (motion.mode === "fly") {
      // Replan once for a newly opened menu. Card reveals alone never
      // interrupt a flight in progress.
      const start = clamp((now()-motion.start)/motion.duration,0,1);
      for (let i=1;i<=24;i++) {
        const point = flightPoint(motion,start+(1-start)*i/24);
        if (!birdOverlaps(panels,point.x,point.y)) continue;
        const target = birdOverlaps(panels,motion.target,motion.landing) ? birdLanding(false) : motion.target;
        const speed = flightSpeed();
        fly(target,{velocity:(target-x)*speed > 0 ? speed : 0});
        break;
      }
    }
  }

  // Solve the ascent and descent separately so a jump ends feet-first
  // even when a button is higher than the launch point.
  function arc(target, mode, landing = support(target)) {
    const distance = Math.abs(target-x);
    const bump = mode === "bump";
    const downHop = mode === "hop" && landing > y+1;
    const lift = downHop ? size*(kind==="bird" ? .2 : .32) :
      mode === "wall" ? 0 : bump ? Math.min(94,42+distance*.21) : 25;
    const crosses = bounds.buttons.length && Math.max(x,target)+half > bounds.left &&
      Math.min(x,target)-half < bounds.right;
    const apex = Math.max(ceiling(),Math.min(y,landing,bump && crosses ? bounds.top : Infinity)-lift);
    const up = Math.sqrt(Math.max(0,y-apex)), down = Math.sqrt(Math.max(0,landing-apex));
    const duration = downHop ? Math.max((up+down)/Math.sqrt(kind==="bird" ? 490 : 820),distance/(kind==="bird" ? 280 : 460)) :
      bump ? .52 : .44+distance/650;
    const speed = (up+down)/duration;
    facing = Math.sign(target-x) || facing;
    // Keep feet clear of the vertical face of a button. Travel across
    // its edge only during the part of the arc above the button top.
    let begin = 0, end = 1;
    if (mode === "hop" && crosses && up+down > 0) {
      const lip = Math.sqrt(Math.max(0,bounds.top-apex));
      begin = Math.max(0,(up-lip)/(up+down));
      end = Math.min(1,(up+lip)/(up+down));
    }
    motion = {mode, start:now(), duration, from:x, target, feet:y, speed, up, landing, begin, end};
    if (kind === "bird" && mode === "hop" && !downHop) {
      // Start moving during the spring if there's a runway before the lip.
      const room = Math.max(0,bounds.left-half-x,x-bounds.right-half);
      motion.begin *= 1-Math.min(1,room/Math.max(1,distance*.35));
      motion.start += .09;
    }
    if (downHop) {
      // Push off with bent legs. Clear the lip before the paws pass below it,
      // then carry horizontal speed through the rest of the descent.
      const edge = facing > 0 ? bounds.right+half : bounds.left-half;
      const clear = crosses && distance ? clamp(Math.abs(edge-x)/distance,0,.99) : 0;
      motion.push = kind === "bird" ? .09 : .13;
      motion.power = end > 0 && end < 1 ? clamp(Math.log(1-clear)/Math.log(1-end),1.25,6) : 1.25;
      motion.start += motion.push;
    }
  }

  function fall(vx = 0, vy = 0) {
    motion = {mode:"fall", vx, vy, start:now()};
    if (kind === "bird" && Math.abs(vx)<60) {
      // Spread the wings and drift into open space on a gentle release.
      facing = y > bounds.top && !overRow(x) ? sideOf(x) : -sideOf(x);
      motion.drift = facing*Math.min(105,Math.max(0,support(x)-y)*1.5);
    } else if (vx) facing = Math.sign(vx);
  }

  // Expanding answer rows, changing sizes and opening the lookup panel can
  // displace a pet. Land on the nearest free side, or above a full-width row.
  function displace(side, panel = false, swept = false) {
    const b = bounds;
    x = onScreen(x);
    y = clamp(y,ceiling(),b.floor);
    let target = onScreen(x + side*size*2);
    if (b.buttons.length && (swept || overRow(x) || overRow(target) ||
        (x < b.left && target > b.right) || (x > b.right && target < b.left))) {
      if (panel && hasRoom(1)) side = 1;
      if (!hasRoom(side) && hasRoom(-side) && !panel) side *= -1;
      if (hasRoom(side)) {
        const boundary = side < 0 ? b.left-half : b.right+half;
        target = onScreen(boundary+side*size*(panel ? .12 : .95));
      } else target = buttonCenter(nearest(x));
    }
    const impact = now()+.11;
    const spin = now() >= stunned;
    visitWall = false;
    stunned = impact+1.44;
    bubble.hidden = true;
    arc(target,"bump");
    motion.start = impact;
    motion.spin = spin;
    // Face the incoming obstacle as the body is knocked backwards.
    facing *= -1;
  }

  function returnLater() {
    sound("away");
    motion = {mode:"away", until:now()+between(2,5)};
  }

  function comeBack() {
    if (kind !== "bird") return enter();
    const side = pick([-1,1]);
    x = side < 0 ? -half : bounds.width+half;
    y = birdPanels(size).length ? bounds.floor-14 : Math.max(ceiling(),bounds.floor*between(.3,.78));
    fly(birdLanding());
  }

  function special(time) {
    if ((preview && preview.id !== "preferences") || stunned > time) return false;
    if (time >= nextTrip) {
      const side = kind === "bird" ? pick([-1,1]) : sideOf(x);
      const safe = Math.min(x,bounds.width-x) <= groundRoom().inner && !overRow(x);
      if (kind === "bird" || safe) {
        nextTrip = time+(kind === "bird" ? between(85,150) : between(100,190));
        const exit = side < 0 ? -half : bounds.width+half;
        if (kind === "bird") exitBird(side);
        else if (Math.random() < .55) {
          facing = -side;
          sound("dig");
          motion = {mode:"dig", start:time, duration:2.35};
        } else walk(exit,true);
        return true;
      }
    }
    if (kind !== "bird" && time >= nextWash) {
      nextWash = time+between(35,65);
      motion = {mode:pick(["paw","wash","chest","nose"]), start:time, duration:between(1.7,2.65)};
      return true;
    }
    return false;
  }

  function enter() {
    const b = bounds;
    turn = 0;
    visitWall = false;
    facing = -1;
    x = onScreen(b.width*.8);
    if (b.buttons.length) x = hasRoom(1) ? (b.width+b.right)/2 : buttonCenter(nearest(x));
    if (kind === "cat") x = spawnPoint(pick([-1,1]));
    if (kind === "bird") x = birdLanding(false);
    rest();
    if (reduced.matches) return;
    if (kind === "bird") {
      const target = x;
      x = b.width+half*.4;
      y = studying || birdPanels(size).length ? b.floor : Math.max(ceiling(),b.floor*.45);
      fly(target);
      return;
    }
    const roll = Math.random();
    if (roll >= .8) {
      const side = hasRoom(1) && hasRoom(-1) ? pick([-1,1]) : hasRoom(1) ? 1 : -1;
      x = spawnPoint(side);
      facing = -sideOf(x);
      y = support(x);
      motion = {mode:"emerge", start:now(), duration:1.85};
    } else {
      const fromLeft = roll < .4;
      const target = !b.buttons.length ? b.width*(fromLeft ? .2 : .8) :
        fromLeft ? b.left/2 : (b.right+b.width)/2;
      x = fromLeft ? -half : b.width+half;
      y = b.floor;
      if (b.buttons.length && !hasRoom(fromLeft ? -1 : 1)) {
        x = fromLeft ? half : b.width-half;
        arc(buttonCenter(nearest(x)),"hop");
      } else walk(onScreen(target));
    }
  }

  // Carry the current trajectory, stride and deadlines between native views.
  function pose(forSettings = false) {
    if (!host || (!forSettings && prefs.petPages === "study")) return null;
    const flying = motion.mode === "fly";
    const animation = drag || menu || reduced.matches ? null : {
      motion:{...motion}, width:bounds.width, floor:bounds.floor, last, distance, turn,
      visitWall, stunned, nextTrip, nextWash, size, resizing:resizing && {...resizing}
    };
    const grounded = !["hop","fly","fall","bump","drag","away","wall","grip","coil"].includes(motion.mode);
    const overButton = !forSettings && overRow(x) && Math.abs(y-bounds.top)<2;
    const studyStart = !studying && Boolean(document.querySelector(".deckStudy [data-start]"));
    const onButton = overButton && grounded && !studyStart;
    return {kind, fraction:x/bounds.width, height:bounds.floor-y, facing, flying,
      animation,
      flight:flying ? {target:motion.target/bounds.width, velocity:flightSpeed(), leaving:motion.leaving} : null,
      away:motion.mode === "away" ? Math.max(.1,motion.until-now()) : 0,
      perched:overButton && studyStart,
      ...(onButton ? {onButton:true, rowLeft:bounds.left/bounds.width, rowRight:bounds.right/bounds.width} : {}),
      ...(pageExit ? {pageExit:true} : {})};
  }

  function shouldBumpOnReturn(saved, fromEdit) {
    if (!studying || reduced.matches || saved.away) return false;
    if (saved.perched) return true;
    return Boolean(fromEdit && bounds.buttons.length &&
      overRow(saved.fraction * bounds.width) &&
      bounds.floor - (saved.height || 0) >= bounds.top - 2);
  }

  function continueMotion(saved, fromEdit = false) {
    const state = saved.animation;
    const scale = bounds.width/state.width;
    const shift = bounds.floor-state.floor;
    motion = {...state.motion};
    for (const key of ["from","target","wall","turnX"]) {
      if (motion[key] != null) motion[key] *= scale;
    }
    for (const key of ["feet","landing","cruise"]) {
      if (motion[key] != null) motion[key] += shift;
    }
    // Keep offscreen coordinates through entrances and excursions.
    x = saved.fraction*bounds.width;
    y = bounds.floor-saved.height;
    ({distance,turn,visitWall,stunned,nextTrip,nextWash,resizing} = state);
    setSize(state.size);
    queuedBump = shouldBumpOnReturn(saved, fromEdit);
    const time = now();
    // Timed paths use their original start time. Integrated motion needs the
    // distance travelled since the source's last frame, including bridge time.
    const elapsed = Math.max(0,time-state.last);
    if (elapsed > 0) advance(time,elapsed);
    last = time;
    // Preserve button support across pages whose footer height differs.
    // Floor pets still collide against the new button row below.
    const previous = saved.onButton && !queuedBump &&
      Number.isFinite(saved.rowLeft) && Number.isFinite(saved.rowRight)
      ? {...bounds, buttons:[{}], left:saved.rowLeft*bounds.width,
          right:saved.rowRight*bounds.width, top:bounds.floor-saved.height}
      : bounds;
    adjust(previous);
    draw(time);
    layout();
  }

  function restore(saved, fromEdit = false) {
    if (!host || !saved || saved.kind !== kind || !Number.isFinite(saved.fraction)) return;
    bounds = measure();
    facing = saved.facing === -1 ? -1 : 1;
    // Settings shares the live trajectory, including any turn in progress.
    if (saved.animation && !reduced.matches) return continueMotion(saved, fromEdit);
    stunned = 0;
    reaction = null;
    queuedBump = false;
    x = onScreen(saved.fraction*bounds.width);
    visitWall = false;
    turn = 0;
    rest();
    if (saved.away && !reduced.matches) {
      motion = {mode:"away", until:now()+saved.away};
      draw(now());
      layout();
      return;
    }
    queuedBump = shouldBumpOnReturn(saved, fromEdit);
    if ((saved.height > 0 || saved.flying) && !reduced.matches) {
      y = clamp(bounds.floor-saved.height,ceiling(),support(x));
      if (saved.flying && kind === "bird" && saved.flight) {
        const {target,velocity,leaving} = saved.flight;
        fly(leaving ? (facing<0 ? -half : bounds.width+half) : onScreen(target*bounds.width),{leaving,velocity});
      } else if (saved.flying && kind === "bird") fly(onScreen(x+facing*size*4));
      else if (!queuedBump && y < support(x)-1) fall();
    }
    if (queuedBump && bounds.buttons.length) adjust(bounds);
    draw(now());
    layout();
  }

  function setSize(value) {
    size = value;
    half = size/2;
    host.style.width = host.style.height = size+"px";
    if (studying && !prefs.browser && !departing) document.body.style.setProperty("--pet-size",size+"px");
  }

  function sync() {
    ({studying,preview,nativeBar} = stage);
    syncTheme();
    // Physics and pointer input use CSS pixels. Keep the sprite and hit area
    // at the chosen physical size, including during an exit or pet-size change.
    const ratio = uiScale / (prefs.uiScale || 1);
    if (ratio !== 1) {
      uiScale = prefs.uiScale || 1;
      setSize(size * ratio);
      if (resizing) {
        resizing.from *= ratio;
        resizing.to *= ratio;
      }
    }
    if (!departing) {
      const nextSize = petSize();
      if (Math.abs((resizing?.to ?? size) - nextSize) > .001) {
        resizing = {from:size, to:nextSize, start:now()};
        if (motion.mode === "walk") walk(onScreen(motion.target));
      }
      if (!prefs.petSpeech) bubble.hidden = true;
      host.ariaLabel = petWords()[kind];
    }
    mount();
    layout();
  }

  function dispose() {
    closeMenu();
    cancelAnimationFrame(frame);
    clearTimeout(timeout);
    clearTimeout(speechTimer);
    window.removeEventListener("resize",layout);
    if (kind === "bird") document.removeEventListener("toggle",panelOpened,true);
    reduced.removeEventListener("change",layout);
    const wasPageExit = pageExit;
    host.remove();
    host = null;
    finished(kind, wasPageExit);
  }

  function leaveOnFoot(side) {
    walk(side<0 ? -half : bounds.width+half,true);
  }

  function exitGround() {
    let side = sideOf(x);
    const margin = Math.min(x,bounds.width-x);
    if (overRow(x)) {
      if (!hasRoom(side) && hasRoom(-side)) side *= -1;
      const edge = side<0 ? bounds.left : bounds.right;
      // On very narrow layouts the button row extends all the way to the exit.
      const target = hasRoom(side) ? onScreen(edge+side*(half+12)) : side<0 ? -half : bounds.width+half;
      arc(target,"hop",bounds.floor);
      motion.exitSide = side;
    } else if (Math.abs(y-bounds.floor)>1) {
      arc(onScreen(x+side*size*.6),"hop",bounds.floor);
      motion.exitSide = side;
    } else if (margin >= half && margin <= groundRoom().inner && Math.random()<.30) {
      facing = -side;
      sound("dig");
      motion = {mode:"dig",start:now(),duration:1.75};
    } else leaveOnFoot(side);
  }

  function exitBird(side = sideOf(x)) {
    if (motion.leaving) return;
    const airborne = motion.mode === "fly";
    if (airborne) side = facing;
    else if (!overRow(x) && Math.abs(y-bounds.floor)<1 &&
        !["hop","fall","bump"].includes(motion.mode) && Math.random()<.2) {
      // One in five floor departures is a walk. Stay on this side of the row.
      return leaveOnFoot(bounds.buttons.length ? (x<bounds.left ? -1 : 1) : sideOf(x));
    }
    fly(side<0 ? -half : bounds.width+half,{leaving:true,velocity:airborne ? flightSpeed() : 0});
  }

  function depart(saved, forPages = false) {
    closeMenu();
    departing = true;
    pageExit = forPages || Boolean(saved?.pageExit);
    drag = resizing = strokes = reaction = null;
    stunned = 0;
    queuedBump = false;
    host.removeAttribute("id");
    host.setAttribute("aria-hidden","true");
    host.style.pointerEvents = "none";
    host.style.zIndex = "79";
    bubble.hidden = true;
    if (saved?.animation && !reduced.matches) {
      const mode = saved.animation.motion?.mode;
      const alreadyExiting = kind === "bird"
        ? Boolean(saved.animation.motion?.leaving)
        : ["peek","emerge","dig","run","away"].includes(mode);
      restore(saved);
      if (!alreadyExiting) {
        if (kind === "bird") exitBird();
        else exitGround();
        layout();
      }
      return;
    }
    if (reduced.matches || motion.mode === "away") return dispose();
    if (kind === "bird") exitBird();
    else if (!["peek","emerge","dig","run"].includes(motion.mode)) exitGround();
    layout();
  }

  function resume() {
    departing = false;
    pageExit = false;
    host.id = "ba-pet";
    host.removeAttribute("aria-hidden");
    host.style.zIndex = "80";
    if (x < half || x > bounds.width-half) {
      // Reselecting a pet mid-exit turns it around where it is.
      const target = spawnPoint(sideOf(x));
      if (kind === "bird") fly(target);
      else walk(target);
    } else if (!["peek","emerge"].includes(motion.mode)) {
      if (kind === "bird" && y<support(x)-1) fly(spawnPoint(sideOf(x)));
      else if (y<support(x)-1) fall();
      else rest(2.6);
    }
    draw(now());
    layout();
  }

  function start() {
    host = document.createElement("div");
    host.id = "ba-pet";
    host.dataset.baPet = kind;
    // Card templates often style all divs. Isolate the pet from those rules.
    host.style.cssText = "position:fixed;inset:0 auto auto 0;display:block;margin:0;padding:0;z-index:80;overflow:visible";
    host.role = "img";
    host.ariaLabel = petWords()[kind];
    setSize(petSize());
    const root = host.attachShadow({mode:"open"});
    root.innerHTML = `<style>${petStyles}</style><span hidden></span><canvas width="32" height="32" aria-hidden="true"></canvas><canvas class="fx" width="48" height="48" aria-hidden="true"></canvas>`;
    sprite = root.querySelector("canvas");
    paint = pixelRenderer(sprite,kind);
    bubble = root.querySelector("span");
    mount();
    window.addEventListener("resize",layout);
    if (kind === "bird") document.addEventListener("toggle",panelOpened,true);
    reduced.addEventListener("change",layout);
    bounds = measure();
    last = now();
    nextTrip = last+(kind === "bird" ? between(35,75) : between(65,145));
    nextWash = last+between(10,26);
    stunned = 0;
    reaction = null;
    queuedBump = false;
    enableDrag();
    if (initial && prefs.petPose?.kind === kind && !prefs.browser) {
      restore(prefs.petPose);
      draw(last);
      layout();
    } else if (!deferEnter) {
      enter();
      draw(last);
      layout();
    }
  }

  function syncTheme() {
    if (!host) return;
    const surface = document.getElementById("swiss");
    const rootData = document.documentElement.dataset;
    const dark = surface
      ? surface.classList.contains("dark")
      : rootData.ba ? rootData.ba === "dark" : Boolean(prefs.dark);
    const design = surface?.dataset.design || rootData.baDesign || prefs.design || "swiss";
    const isStill = design === "still";
    const isNative = design === "native";
    const set = (key, value) => {
      if (value) host.style.setProperty("--ba-pet-" + key, value);
      else host.style.removeProperty("--ba-pet-" + key);
    };
    if (surface) {
      const cs = getComputedStyle(surface);
      const read = name => cs.getPropertyValue(name).trim();
      const accent = read("--hot");
      const danger = isNative ? read("--state-learn") : read("--a");
      set("bg", read("--cardbg"));
      set("fg", read("--fg"));
      set("line", read(isStill ? "--rule" : "--line"));
      set("tint", read("--tint"));
      set("accent", accent);
      set("accent-text", read("--accent-text") || accent);
      set("danger", danger || (dark ? "#f87171" : "#dc2626"));
    } else if (isNative) {
      // Native cards can supply light --fg without a matching --cardbg.
      set("bg", dark ? "#363636" : "#ffffff");
      set("fg", dark ? "#fcfcfc" : "#020202");
      set("line", dark ? "#484848" : "#c4c4c4");
      set("tint", dark ? "#474747" : "#eaeaea");
      set("accent", dark ? "#60a5fa" : "#3b82f6");
      set("accent-text", dark ? "#93c5fd" : "#1d4ed8");
      set("danger", dark ? "#f87171" : "#dc2626");
    } else {
      const accentFallback = isStill
        ? (dark ? "#dadada" : "#171717")
        : (dark ? "#ff603d" : "#ff4529");
      const accentTextFallback = isStill
        ? (dark ? "#e2e2e2" : "#171717")
        : accentFallback;
      set("bg", `var(--ba-panel,var(--ba-bg,var(--paper,${dark ? "#181917" : "#f6f5ee"})))`);
      set("fg", `var(--ba-fg,var(--ink,${dark ? "#d9dad2" : "#191a18"}))`);
      set("line", `var(--ba-line,${dark ? "#343632" : "#d3d4ca"})`);
      set("tint", `var(--ba-btn,${dark ? "#292a27" : "#eaeae4"})`);
      set("accent", `var(--ba-accent,${accentFallback})`);
      set("accent-text", `var(--ba-accent,${accentTextFallback})`);
      set("danger", dark ? "#d87461" : "#c53626");
    }
    set("radius", isStill ? "12px" : isNative ? "8px" : "6px");
    set("font", isNative
      ? '-apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'
      : '"DM Sans", sans-serif');
    set("shadow", dark ? "rgb(0 0 0 / 42%)" : "rgb(0 0 0 / 12%)");
  }

  function mount() {
    const parent = preview || document.body;
    if (host.parentNode !== parent) {
      if (preview) host.popover = "manual";
      else host.removeAttribute("popover");
      parent.append(host);
      if (preview) host.showPopover();
    }
    syncTheme();
  }

  function closeMenu() {
    if (!menu) return;
    menu.remove();
    menu = null;
    window.removeEventListener("pointerdown", outside, true);
    window.removeEventListener("keydown", menuKey, true);
    window.removeEventListener("blur", closeMenu);
    if (prefs.nativePet) pycmd("better-pet:close");
    if (motion.mode === "think") rest(1.6);
    if (motion.mode === "thinkDrop") fall();
    layout();
  }

  function outside(e) {
    if (!e.composedPath().includes(menu)) closeMenu();
  }

  function menuKey(e) {
    if (!menu) return;
    e.stopImmediatePropagation();
    const items = [...menu.querySelectorAll("button")];
    const current = items.indexOf(host.shadowRoot.activeElement);
    if (e.key === "Escape") closeMenu();
    else if (e.key === "Enter" || e.key === " ") items[current]?.click();
    else if (["Tab","ArrowDown","ArrowUp"].includes(e.key)) {
      const step = e.key === "ArrowUp" || e.shiftKey ? -1 : 1;
      items[(current+items.length+step)%items.length].focus();
    }
    e.preventDefault();
  }

  function positionMenu() {
    // The popover lives in the top layer, outside the sprite's transform.
    // Anchor it to the moving pet and keep it clear of the answer buttons.
    const width = menu.offsetWidth, height = menu.offsetHeight;
    const right = x+size*.8+8;
    const left = clamp(right+width <= bounds.width-8 ? right : x-half-width-12,
      8,bounds.width-width-8);
    const overBar = left < bounds.right && left+width > bounds.left;
    const offset = left < x+half && left+width > x-half ? size : half;
    const bottom = Math.min(y-offset,overBar ? bounds.top : bounds.floor);
    menu.style.left = left+"px";
    const top = Math.max(8,bottom-height-8);
    menu.style.top = top+"px";
    menu.style.transformOrigin = clamp(x-left,0,width)+"px "+clamp(y-half-top,0,height)+"px";
  }

  function openMenu(e, launching = false) {
    e.preventDefault();
    e.stopPropagation();
    if (drag || menu) return;
    syncTheme();
    const words = petWords();
    menu = document.createElement("div");
    menu.popover = "manual";
    menu.className = "dropmenu";
    menu.role = "menu";
    menu.ariaLabel = words[kind];
    const sizes = document.createElement("div");
    sizes.role = "group";
    sizes.ariaLabel = words.size;
    menu.append(sizes);
    for (const [value,letter] of Object.entries({small:"S",regular:"M",big:"L",remove:""})) {
      const item = document.createElement("button");
      item.type = "button";
      item.dataset.value = value;
      if (value === "remove") {
        item.role = "menuitem";
        item.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h18M9 6V3h6v3m-10 0 1 14q0 1 1 1h10q1 0 1-1l1-14M10 10v7m4-7v7"/></svg>';
        item.append(words.remove);
      } else {
        item.role = "menuitemradio";
        item.ariaChecked = String(value === prefs.petSize);
        item.ariaLabel = item.title = words[value];
        item.textContent = letter;
      }
      item.onclick = event => {
        event.stopPropagation();
        closeMenu();
        if (prefs.nativePet) pycmd("better-pet:"+value);
        else rpc("pref",value === "remove" ? {name:"showPet",value:false} : {name:"petSize",value});
      };
      (value === "remove" ? menu : sizes).append(item);
    }
    host.shadowRoot.append(menu);
    menu.showPopover();
    positionMenu();
    if (!reduced.matches) menu.animate([{opacity:0, transform:"scale(.92)"}, {opacity:1, transform:"none"}],
      {duration:145, easing:"cubic-bezier(.2,.8,.2,1)"});
    menu.querySelector('[aria-checked="true"]')?.focus({preventScroll:true});
    window.addEventListener("pointerdown",outside,true);
    window.addEventListener("keydown",menuKey,true);
    window.addEventListener("blur",closeMenu);
    if (prefs.nativePet) pycmd("better-pet:open");
    bubble.hidden = true;
    stunned = 0;
    strokes = null;
    if (launching) return;
    x = onScreen(x);
    const landing = support(x);
    const airborne = !reduced.matches && y<landing-1;
    motion = {mode:airborne ? "thinkDrop" : "think", start:now(), feet:y,
      duration:Math.sqrt(2*Math.max(0,landing-y)/(kind === "bird" ? 530 : 1640)),
      name:pick(["ponder","curious"]), air:pick(["hover","flutter"])};
    if (!airborne) y = landing;
    layout();
  }

  function stroke(e) {
    if (e.buttons || reduced.matches || menu || now()<stunned ||
        !["rest","walk","pat","sniff","nose","paw","chest","wash"].includes(motion.mode)) return;
    const time = now();
    if (!strokes || time-strokes.time>.65) {
      strokes = {x:e.clientX, y:e.clientY, dx:0, dy:0, time};
      return;
    }
    const dx = e.clientX-strokes.x, dy = e.clientY-strokes.y;
    if (Math.hypot(dx,dy) < size*.12) return;
    const reverse = dx*strokes.dx+dy*strokes.dy < 0;
    strokes = {x:e.clientX,y:e.clientY,dx,dy,time};
    if (motion.mode === "pat") motion.stop = time+1.05;
    else if (reverse) {
      sound("pat");
      motion = {mode:"pat", name:pick(["nuzzle","purr"]), start:time, stop:time+1.05};
      layout();
    }
  }

  function enableDrag() {
    host.oncontextmenu = openMenu;
    let tap;
    function doubleClick(e) {
      if (menu || drag) return;
      tap = null;
      const launch = kind === "bird" && !reduced.matches && motion.mode !== "fly" &&
        Math.abs(y-support(x))<=1;
      openMenu(e,launch);
      if (launch) {
        fly(onScreen(bounds.width*(x < bounds.width/2 ? .82 : .18)));
        layout();
      }
    }
    // Some WebEngine builds report two independent clicks after pointer
    // capture. Recognise those too, while keeping native double-click timing.
    host.ondblclick = doubleClick;
    host.onclick = e => {
      if (menu || motion.mode !== "rest") return;
      if (tap && now()-tap.time<.44 && Math.hypot(e.clientX-tap.x,e.clientY-tap.y)<8) doubleClick(e);
      else tap = {x:e.clientX, y:e.clientY, time:now()};
    };
    host.onpointerdown = e => {
      if (e.button || e.ctrlKey || drag || menu) return;
      e.preventDefault();
      host.setPointerCapture(e.pointerId);
      sound("pickup");
      strokes = null;
      drag = {id:e.pointerId, dx:e.clientX-x, dy:e.clientY-y, time:now(), vx:0, vy:0,
        samples:[{x,y,time:now()}]};
      visitWall = false;
      stunned = 0;
      motion = {mode:"drag", start:now()};
      layout();
    };
    host.onpointermove = e => {
      if (!drag) return stroke(e);
      if (drag?.id !== e.pointerId) return;
      const time = now();
      x = onScreen(e.clientX-drag.dx);
      y = clamp(e.clientY-drag.dy,ceiling(),support(x));
      if (Math.hypot(x-drag.samples[0].x,y-drag.samples[0].y)>4) tap = null;
      // A short displacement window keeps one repeated final event or a
      // coalesced trackpad sample from erasing the momentum of a flick.
      const samples = drag.samples;
      samples.push({x,y,time});
      while (samples.length>2 && samples[1].time < time-.085) samples.shift();
      const dt = Math.max(.016,time-samples[0].time);
      drag.vx = clamp((x-samples[0].x)/dt,-1550,1550);
      drag.vy = clamp((y-samples[0].y)/dt,-1200,1200);
      drag.time = time;
      layout();
    };
    host.onlostpointercapture = e => {
      if (drag?.id !== e.pointerId) return;
      const gain = clamp((.13-(now()-drag.time))/.085,0,1);
      if (drag.samples.length === 1 && Math.abs(y-support(x))<1) rest();
      else fall(drag.vx*gain,drag.vy*gain);
      drag = null;
      if (reduced.matches) rest();
      layout();
    };
  }

  function roam() {
    const b = bounds;
    turn++;
    if (kind === "bird" && Math.random()<.3) {
      const target = birdLanding();
      // Occasionally pass the landing spot and circle back to it.
      if (Math.random()<.35 && !birdPanels(size).length) {
        const beyond = onScreen(target+Math.sign(target-x)*between(3.2,5)*size);
        if (Math.abs(beyond-target)>=size*2.5) return fly(target,{turnX:beyond});
      }
      return fly(target);
    }
    if (overRow(x)) {
      let side = x < (b.left+b.right)/2 ? -1 : 1;
      if (!hasRoom(side)) side *= -1;
      if (hasRoom(side)) {
        const edge = side < 0 ? b.left : b.right;
        // Walk along a wide row before stepping off. Head for the wall
        // afterwards, so we don't immediately jump back onto the same button.
        if (Math.abs(edge-x) > size*1.25) {
          walk(edge-side*half);
          motion.dropSide = side;
          return;
        }
        visitWall = true;
        return hopDown(side);
      }
      // On narrow screens the row fills the width.
      if (b.buttons.length > 1) return walk(buttonCenter(x > b.width/2 ? b.buttons[0] : b.buttons.at(-1)));
      return rest();
    }

    const leftSide = x < b.left;
    const min = b.buttons.length && !leftSide ? b.right+half+3 : half;
    const max = leftSide ? b.left-half-3 : b.width-half;
    if (kind === "bird") {
      const gap = leftSide ? max-x : x-min;
      const stride = between(1.2,2.4)*size;
      const toward = b.buttons.length && !visitWall;
      visitWall = false;
      if (toward && gap <= size*1.3) return arc(buttonCenter(nearest(x)),"hop");
      const direction = (b.buttons.length ? leftSide : x < b.width/2) ? 1 : -1;
      const travel = toward ? Math.min(stride,gap-size*.85) : b.buttons.length ? -stride : stride;
      const next = clamp(x+direction*travel,min,max);
      if (birdOverlaps(birdPanels(size),next,y) || Math.abs(next-x)<3) return fly(birdLanding());
      walk(next);
      motion.perch = toward && gap-stride <= size*1.3;
      return;
    }
    const wall = leftSide || (!b.buttons.length && x < b.width/2) ? half : b.width-half;
    const nearWall = Math.abs(x-wall) < size*1.8;
    if (!b.buttons.length && turn%4 === 3) visitWall = true;
    if (visitWall && !nearWall) {
      const runUp = kind === "cat" ? size*1.15 : 0;
      return walk(clamp(wall+(wall === half ? runUp : -runUp),min,max));
    }
    const reachedWall = visitWall;
    visitWall = false;
    if (kind === "cat" && (reachedWall || turn%4 === 3) && nearWall) {
      facing = wall === half ? -1 : 1;
      motion = {mode:"coil", start:now(), wall};
      return;
    }
    if (kind === "dog" && (reachedWall || turn%6 === 5) && nearWall) {
      facing = wall === half ? -1 : 1;
      motion = {mode:"sniff", until:now()+1.65};
      return;
    }
    if (b.buttons.length && (Math.abs(x-(leftSide ? max : min)) < size*.65 || max-min < 12)) {
      return arc(buttonCenter(leftSide ? b.buttons[0] : b.buttons.at(-1)),"hop");
    }
    const stride = between(1.4,3.1)*size;
    const direction = b.buttons.length && turn%3 === 1 ? (leftSide ? 1 : -1) :
      x-min < max-x ? 1 : -1;
    walk(clamp(x+direction*stride,min,max));
  }

  function hopDown(side) {
    const edge = side < 0 ? bounds.left : bounds.right;
    const reach = kind === "bird" ? 1.65 : kind === "cat" ? 1.2 : .95;
    arc(onScreen(edge+side*(half+size*reach)),"hop");
  }

  function adjust(previous) {
    const b = bounds;
    if (drag) {
      x = onScreen(x);
      y = clamp(y,ceiling(),support(x));
      return;
    }
    if (reduced.matches) {
      stunned = 0;
      x = onScreen(x);
      return rest();
    }
    if (menu && motion.mode !== "fly") {
      x = onScreen(x);
      if (motion.mode === "think") y = support(x);
      return;
    }
    if (motion.mode === "away") return;
    if (motion.mode === "run") {
      motion.target = facing<0 ? -half : b.width+half;
      if (facing>0 && x>motion.target) x = motion.target;
      if (kind === "bird" && overRow(x)) return fly(motion.target,{leaving:true,velocity:motion.speed});
      y = support(x);
      return;
    }
    if (b.width < previous.width && x+half > b.width) return displace(-1,true);
    if (queuedBump && b.buttons.length) {
      queuedBump = false;
      return displace(sideOf(x));
    }
    if (motion.mode === "fly") {
      // Preserve the flight path through a reveal. Only retarget the landing.
      if (!motion.leaving) {
        motion.target = onScreen(motion.target);
        motion.landing = support(motion.target);
      }
      return;
    }
    // When the lookup pane closes, the whole answer row sweeps to the right.
    // Use its old edge, even if the new centre has already passed the pet.
    if (previous.buttons.length && b.right > previous.right && b.left > previous.left &&
        x >= previous.right && x-half < b.right && y > b.top+1 && hasRoom(1)) {
      return displace(1,false,true);
    }
    if (["coil","wall","grip"].includes(motion.mode) && b.width !== previous.width) return fall();
    // A reveal, rating or page change can alter button height without striking
    // a pet already standing on the row. Ride up when taller, fall when shorter.
    if (previous.buttons.length && b.buttons.length && !(b.width < previous.width && x+half > b.width) &&
        Math.abs(y-previous.top)<2 && x+half>previous.left && x-half<previous.right &&
        !["hop","fall","bump","wall","grip","coil"].includes(motion.mode)) {
      if (!overRow(x) || b.top > y+1) return fall();
      y = b.top;
    }
    if (motion.mode === "bump" && b.width === previous.width) return;
    if (["peek","emerge"].includes(motion.mode)) {
      if (overRow(x) && hasRoom(1)) x = (b.width+b.right)/2;
      y = support(x);
      return;
    }
    if (b.floor !== previous.floor) y += b.floor-previous.floor;
    y = clamp(y,ceiling(),b.floor);
    if (overRow(x) && y > b.top+1) return displace(x < (b.left+b.right)/2 ? -1 : 1);
    if (["rest","walk","react","pat","paw","wash","chest","nose","sniff","land"].includes(motion.mode)
        && y < support(x)-1) return fall();
    if (motion.mode === "walk") {
      // A new button farther along the route shortens the walk only at its edge.
      if (b.buttons.length && !overRow(x)) {
        if (x < b.left) motion.target = Math.min(motion.target,b.left-half);
        else motion.target = Math.max(motion.target,b.right+half);
      } else if (overRow(x) && !overRow(motion.target)) return rest(.3);
      return;
    }
    if (motion.target != null && !["walk","wall"].includes(motion.mode) &&
        (motion.target > b.width-half || motion.landing !== support(motion.target))) fall();
  }

  function advance(time, dt) {
    const m = motion, b = bounds;
    switch (m.mode) {
      case "drag": case "think": return;
      case "thinkDrop": {
        const t = clamp((time-m.start)/m.duration,0,1);
        const progress = kind === "bird" ? t*t*(3-2*t) : t*t;
        y = m.feet+(support(x)-m.feet)*progress;
        if (t===1) { m.mode = "think"; m.start = time; }
        return;
      }
      case "pat":
        if (time > m.stop+.85) rest(1.8);
        return;
      case "peek": case "emerge":
        if (m.mode === "emerge" && !m.sounded) {
          m.sounded = true;
          if (time-m.start < .25) sound("dig");
        }
        if (time-m.start >= (m.duration ?? 1.85)) departing ? exitGround() : rest(1.1);
        return;
      case "rest":
        if (reaction && time >= reaction.expires) reaction = null;
        if (time < stunned) return;
        if (m.recenter && b.buttons.length && overRow(x) &&
            !b.buttons.some(r => x >= r.left+half*.3 && x <= r.right-half*.3)) {
          walk(buttonCenter(nearest(x)));
          return;
        }
        if (reaction) {
          const {name, line, cue, duration} = reaction;
          reaction = null;
          reacted = time;
          motion = {mode:"react", name, start:time, duration};
          if (line && prefs.petSpeech) speak(line);
          sound(cue);
        } else if (time >= m.until && !special(time)) roam();
        return;
      case "react": case "paw": case "wash": case "chest": case "nose":
        if (time-m.start >= m.duration) rest(.9);
        return;
      case "dig":
        if (time-m.start >= m.duration) returnLater();
        return;
      case "away":
        if (time>=m.until) comeBack();
        return;
      case "fly": {
        const t = clamp((time-m.start)/m.duration,0,1);
        const point = flightPoint(m,t);
        if (m.bankAt) facing = Math.sign(m.turnX-m.from)*(t < m.bankAt ? 1 : -1);
        x = point.x;
        y = clamp(point.y,ceiling(),support(x));
        if (t===1) {
          if (m.leaving) returnLater();
          else if (menu) motion = {mode:"think", name:pick(["ponder","curious"]), start:time};
          else rest();
        }
        return;
      }
      case "sniff":
        if (time >= m.until) {
          facing *= -1;
          rest(1);
        }
        return;
      case "run": case "walk": {
        const step = Math.min(Math.abs(m.target-x),kind==="bird" ? birdStep(m,dt) : m.speed*dt);
        x += facing*step;
        distance += step*32/size;
        if (Math.abs(m.target-x) < .1) {
          if (m.leaving) return returnLater();
          if (m.dropSide && overRow(x) && hasRoom(m.dropSide)) {
            if (kind === "bird") visitWall = true;
            return hopDown(m.dropSide);
          }
          if (m.perch && b.buttons.length && !overRow(x) &&
              Math.min(Math.abs(x-b.left),Math.abs(x-b.right)) <= size*1.9)
            return arc(buttonCenter(nearest(x)),"hop");
          rest();
        }
        return;
      }
      case "coil":
        if (time-m.start >= .24) arc(m.wall,"wall",Math.max(ceiling(),b.floor-size*2.15));
        return;
      case "grip": {
        const t = clamp((time-m.start-.22)/2.1,0,1);
        // Brief catch, then slip faster with a small pull on each paw stroke.
        const slip = t*t*(1.55-.55*t) - .012*Math.sin(6*Math.PI*t);
        y = m.feet+(support(x)-m.feet)*Math.max(0,slip);
        if (t >= 1) motion = {mode:"land", until:time+.26};
        return;
      }
      case "land":
        if (time >= m.until) {
          if (m.touchdown) rest();
          else { facing *= -1; rest(1.2); }
        }
        return;
      case "fall": {
        // Substep fast throws so the feet cannot tunnel through a button edge.
        for (let remaining=dt;remaining>0;remaining-=1/120) {
          const h = Math.min(remaining,1/120);
          if (m.drift) m.vx += (m.drift-m.vx)*(1-Math.exp(-7*h));
          x += m.vx*h;
          m.vx *= Math.exp(-.65*h);
          if (x < half || x > b.width-half) {
            x = onScreen(x);
            m.vx *= -.56;
          }
          if (y > b.top+1 && overRow(x)) return displace(m.vx > 0 ? -1 : 1);
          // Wing drag limits a dropped bird's descent to 200 px/s.
          const gravity = kind === "bird" ? 800-4*m.vy : 1640;
          y += m.vy*h + gravity*h*h/2;
          m.vy += gravity*h;
          if (y < ceiling()) { y = ceiling(); m.vy = Math.abs(m.vy)*.38; }
          // Finish the full frame of travel before handing momentum to the glide.
          if (kind === "bird" && remaining <= 1/120 && time-m.start > .24 && m.vy > -120 &&
              y < support(x)-size) {
            const direction = Math.sign(m.vx) || -sideOf(x);
            const reach = clamp(Math.max(Math.abs(m.vx)*.72,(b.floor-y)*.85),size*1.6,740);
            fly(onScreen(x+direction*reach),{velocity:m.vx,vy:m.vy});
            return;
          }
          if (y >= support(x) && m.vy >= 0) {
            y = support(x);
            if (m.vy > 340 && !m.bounced) {
              sound("land");
              m.bounced = true;
              m.vy *= -.29;
              m.vx *= .68;
            } else if (Math.abs(m.vx)>55) {
              m.vx *= Math.exp(-10*h);
              m.vy = 0;
            } else {
              if (overRow(x) && !b.buttons.some(r => x >= r.left+half*.3 && x <= r.right-half*.3)) {
                // Finish spinning before stepping from a gap to the nearest button.
                if (time < stunned) rest(undefined, true);
                else walk(buttonCenter(nearest(x)));
              } else motion = {mode:"land", until:time+.16, touchdown:kind==="bird", start:time};
              return;
            }
          }
        }
        return;
      }
      default: {
        const t = clamp((time-m.start)/m.duration,0,1);
        let progress = t;
        if (m.mode === "bump") {
          if (time < m.start) return;
          if (m.spin) { sound("spin"); m.spin = false; }
          progress = 1-(1-t)**2;
        }
        if (m.push) progress = 1-(1-t)**m.power;
        else if (m.mode === "hop") {
          const u = clamp((t-m.begin)/Math.max(.01,m.end-m.begin),0,1);
          progress = u*u*(3-2*u);
        }
        x = m.from+(m.target-m.from)*progress;
        y = m.feet+(m.speed*m.duration*t-m.up)**2-m.up**2;
        if (t === 1) {
          if (m.exitSide) leaveOnFoot(m.exitSide);
          else if (m.mode === "wall") motion = {mode:"grip", start:time, feet:y};
          else if (m.push || kind === "bird" && m.mode === "hop") {
            sound("land");
            motion = {mode:"land",touchdown:true,start:time,until:time+.18};
          }
          else rest();
        }
      }
    }
  }

  function draw(time) {
    const mode = motion.mode;
    if (host.dataset.motion !== mode) host.dataset.motion = mode;
    host.style.transform = `translate3d(${x-half}px,${y-size}px,0)`;
    // A popover can paint beyond the reviewer during an entrance, exit or throw.
    host.style.clipPath = bounds.width < innerWidth
      ? `inset(-100vh ${x+half-bounds.width}px -100vh -100vw)` : "";
    host.style.pointerEvents = departing || ["peek","emerge","away"].includes(mode) ? "none" : "auto";
    host.style.opacity = mode === "away" ? "0" : "1";
    const elapsed = time-(motion.start ?? time);
    const progress = motion.duration ? clamp(elapsed/motion.duration,0,1) : 0;
    const stars = time < stunned && !reduced.matches &&
      (mode !== "bump" || elapsed >= 0) && !["walk","run","fly"].includes(mode);
    const wave = Math.sin(elapsed*10);
    let pose = motion.name || mode, angle = 0, dx = 0;
    if (mode === "run") {
      pose = "walk";
    } else if (motion.push || kind === "bird" && mode === "hop") {
      const rising = progress < motion.up/(motion.speed*motion.duration);
      pose = elapsed<0 ? "brace" : kind==="bird" ? "flutterDown" : rising ? "spring" : "reachDown";
      angle = -facing*10*Math.sin(2*Math.PI*progress);
    } else if (motion.touchdown) {
      pose = elapsed < .11 ? "brace" : "rest";
    } else if (mode === "pat") {
      const strength = clamp((motion.stop+.85-time)/.85,0,1);
      if (strength<.23) pose = "rest";
    } else if (mode === "thinkDrop") {
      pose = kind === "bird" ? motion.air : "fall";
      angle = (kind === "bird" ? 6 : 14)*wave;
    } else if (mode === "think") {
      angle = pose==="curious" ? facing*(4+2*Math.sin(elapsed*2)) : 0;
    } else if (mode === "drag") {
      const sway = drag.vx*Math.exp(-12*(time-drag.time));
      angle = clamp(sway*.014,-16,16) + wave*3;
      dx = -sway*.005;
    } else if (mode === "fall") {
      angle = kind === "bird" ? facing*(clamp(motion.vy*.05,-12,12)+3*wave) : clamp(motion.vx*.02,-23,23);
    } else if (mode === "fly") {
      const next = flightPoint(motion,Math.min(1,progress+.04/motion.duration));
      const pitch = clamp((next.y-y)*1.25,-15,11);
      const flare = !motion.leaving && motion.duration-elapsed<.24;
      if (flare) pose = "flutterDown";
      else if (pitch > -6 && elapsed%1.25>.52) pose = "glide";
      angle = facing*(pitch+wave*2);
      if (motion.bankAt) {
        const offset = (progress-motion.bankAt)*motion.duration;
        const roll = Math.max(0,1-Math.abs(offset)/.32);
        if (Math.abs(offset)<.105) pose = "bank";
        angle = angle*(1-roll) - Math.sign(motion.turnX-motion.from)*roll*21;
      }
    } else if (mode === "bump") {
      if (elapsed < 0) pose = "brace";
      else {
        const recoil = Math.sin(Math.PI * progress**.72);
        angle = -facing*(kind === "bird" ? 48 : 65)*recoil;
      }
    } else if (stars && (mode === "rest" || mode === "land")) {
      pose = "stunned";
      angle = 8*Math.sin((time-(stunned-1.44))*10);
    } else if (mode === "emerge") {
      angle = -facing*(8+5*wave)*Math.sin(Math.PI*progress);
    } else if (mode === "dig") {
      angle = facing*(6+4*wave);
    } else if (mode === "react") {
      const envelope = Math.sin(Math.PI*progress);
      switch (pose) {
        case "droop": angle = facing*12*envelope; break;
        case "shake": dx = wave*size*.06; break;
        case "sob": dx = Math.sin(28*elapsed)*size*.04; break;
        case "slump": angle = facing*38*envelope; break;
      }
    }
    if (reduced.matches) { angle = dx = 0; }
    if (host.dataset.pose !== pose) host.dataset.pose = pose;
    host.toggleAttribute("data-stunned",stars);
    paint(pose,reduced.matches ? 0 : time,elapsed,distance,reduced.matches,motion.duration,facing,stars);
    sprite.style.transformOrigin = ["fly","drag","fall","bump"].includes(mode) ? "50% 50%" : "50% 100%";
    sprite.style.transform = `translateX(${Math.round(dx)}px) rotate(${Math.round(angle)}deg) scaleX(${facing})`;
    if (!reduced.matches && mode !== "react") bubble.hidden = true;
    if (bubble.hidden) return;
    // Clear the button bar only if the bubble actually overlaps it.
    const center = clamp(x,92,bounds.width-92);
    const halfWidth = bubble.offsetWidth/2;
    const crossesBar = center+halfWidth > bounds.left && center-halfWidth < bounds.right;
    const head = size*(kind === "dog" ? 26 : 28)/32;
    const clearance = Math.max(head,crossesBar ? y-bounds.top : 0)+5;
    const below = y-clearance-bubble.offsetHeight < bounds.ceiling;
    bubble.style.bottom = below ? "auto" : clearance+"px";
    bubble.style.top = below ? "calc(100% + 6px)" : "auto";
    bubble.style.left = (half+center-x)+"px";
    bubble.style.transform = "translateX(-50%)";
  }

  function tick() {
    frame = null;
    if (stage.suspended) return;
    // Falls are already substepped. Preserve momentum through a slow paint
    // just as continueMotion does when the scene changes documents.
    const time = now(), dt = Math.min(motion.mode === "fall" ? .25 : .05, time-last);
    last = time;
    const needsLayout = needsMeasure || resizing;
    if (needsMeasure) {
      const previous = bounds;
      bounds = measure();
      needsMeasure = false;
      host.style.visibility = bounds.width < size ? "hidden" : "visible";
      if (bounds.width < size) {
        if (departing) dispose();
        return;
      }
      if (queuedBump || reduced.matches || ["width","floor","ceiling","left","right","top"].some(k => previous[k] !== bounds[k])) {
        adjust(previous);
      }
    }
    if (resizing) {
      const t = reduced.matches ? 1 : clamp((time-resizing.start)/.32,0,1);
      const oldSupport = support(x);
      setSize(resizing.from + (resizing.to-resizing.from)*t*t*(3-2*t));
      if (t === 1) resizing = null;
      // Entrances and excursions deliberately cross the viewport edge.
      // Clamping an incoming walk skips the first part of its path.
      if (motion.mode !== "fly" && motion.mode !== "away" &&
          !(motion.mode === "walk" && (x < half && facing > 0 || x > bounds.width-half && facing < 0))) {
        x = onScreen(x);
      }
      if (oldSupport !== support(x)) adjust(bounds);
    }
    const followMenu = menu && (motion.mode === "thinkDrop" || motion.mode === "think" && needsLayout);
    if (!reduced.matches) advance(time,dt);
    if (followMenu) positionMenu();
    if (departing) {
      if (reduced.matches || motion.mode === "away") return dispose();
      if (motion.mode === "rest" && time>=stunned) {
        if (kind === "bird") exitBird();
        else exitGround();
      }
    }
    draw(time);
    if (!reduced.matches) {
      if (motion.until && !motion.touchdown && !resizing && time >= stunned) {
        const delay = Math.min(125,Math.max(16,(motion.until-time)*1000));
        timeout = setTimeout(() => { frame = requestAnimationFrame(tick); },delay);
      }
      else frame = requestAnimationFrame(tick);
    }
  }

  function rate(ease) {
    if (!host || !studying || menu) return;
    const success = ease >= 3;
    streak = success ? Math.max(0,streak)+1 : Math.min(0,streak)-1;
    rated++;
    const time = now();
    if (prefs.petSpeech) answers++;
    const candidate = prefs.petSpeech && answers >= 5 && time-spoke >= 45 && petWords().lines[ease-1];
    const line = candidate && (candidate !== lastLine || answers >= 10) ? candidate : null;
    const strong = streak >= 8 || streak <= -5;
    const cue = success ? (strong ? "great" : "good") : (strong ? "sad" : "hard");
    if (reduced.matches) {
      if (line) { speak(line); sound(cue); layout(); }
      return;
    }
    // Reserve the first gesture for speech. Keep one pending response while
    // the pet is busy, and discard stale feedback after a long absence.
    if (time-reacted < 32 || (reaction && time < reaction.expires && !line)) return;
    if (!line && !strong && (rated < (prefs.petSpeech ? 5 : 4) || Math.random() >= .32)) return;
    const choices = strong ? (success ? ["confetti","hearts"] : ["sob","slump"]) :
      (success ? ["nod","wiggle","cheer"] : ["droop","tear","shake"]);
    reaction = {name:pick(choices), line, cue, duration:line ? 2.8 : strong ? 2.45 : 1.65, expires:time+7};
    rated = 0;
    if (strong) streak = 0;
    layout();
  }

  function speak(line) {
    lastLine = line;
    spoke = now();
    answers = 0;
    bubble.textContent = line;
    syncTheme();
    clearTimeout(speechTimer);
    bubble.hidden = false;
    if (reduced.matches) speechTimer = setTimeout(() => bubble.hidden = true, 2800);
  }
  start();
  return {kind, sync, depart, resume, dispose, rate, layout, pose, restore, closeMenu,
    get departing() { return departing; },
    get pageExit() { return pageExit; },
    beginReview() { if (!reduced.matches) queuedBump = pose()?.perched; }};
}
