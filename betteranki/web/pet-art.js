// Each sprite is drawn on the same 32-pixel grid, including its outline.
// Keep paws, ears, wings and tails on whole pixels at every animation step.
const petColors = {
  k:"#302435", n:"#1b2036", w:"#fff8df", c:"#f8ce99", h:"#ffdb83",
  o:"#f69b42", r:"#c95a30", b:"#95502e", d:"#643649", p:"#ff8177",
  a:"#60e2cf", t:"#21a6ae", u:"#33699c", v:"#2d416e", y:"#ffbe36"
};

function petPixels(kind, mode, frame, blink = false, reach = 0) {
  const grid = Array.from({length:32}, () => Array(32).fill("."));
  function rect(x,y,w,h,color) {
    for (let j=Math.round(y); j<Math.round(y)+h; j++)
      if (grid[j]) grid[j].fill(color,Math.max(0,Math.round(x)),Math.max(0,Math.round(x)+w));
  }
  function stamp(x,y,rows) {
    rows.forEach((row,j) => {
      for (let i=0;i<row.length;i++) if (row[i] !== ".") rect(x+i,y+j,1,1,row[i]);
    });
  }
  function line(x,y,endX,endY,width,color) {
    const n = Math.max(1,Math.abs(endX-x),Math.abs(endY-y));
    for (let i=0;i<=n;i++) rect(x+(endX-x)*i/n-(width>>1),y+(endY-y)*i/n-(width>>1),width,width,color);
  }
  const petted = mode === "nuzzle" || mode === "purr";
  const thinking = ["ponder","curious","hover","flutter"].includes(mode);
  const happy = ["nod","cheer","wiggle","confetti","hearts"].includes(mode);
  const sad = ["sob","slump","tear","shake","droop"].includes(mode);
  const wash = ["paw","wash","chest","nose"].includes(mode);
  function eye(x,y) {
    if (petted) return stamp(x-1,y,["...","n.n",".n."]);
    if (thinking && !blink) {
      const offset = (mode==="curious" || mode==="flutter") && frame<4 ? 1 : 0;
      stamp(x+offset,y-1,["nn","wn","nn"]);
      return;
    }
    if (mode === "stunned" || mode === "bump") return stamp(x-1,y,["n.n",".n.","n.n"]);
    if (happy) return stamp(x-1,y,[".n.","n.n"]);
    if (sad) {
      stamp(x-1,y,["n.n",".n."]);
      if (mode === "sob" || mode === "tear" && x>16)
        stamp(x,y+2+frame%4,["a","aa","t"]);
      return;
    }
    if (wash) return stamp(x-1,y,["...","nnn"]);
    stamp(x,y,blink ? ["...","nnn"] : ["nn","wn","nn"]);
  }
  const running = mode === "run";
  const walking = mode === "walk" || running;
  const beat = walking ? Math.floor(frame*8/(kind==="bird" ? 14 : 12)) : frame%8;
  const wave = [0,1,2,1,0,-1,-2,-1][beat];
  const dig = mode === "dig" || mode === "emerge", fall = mode === "fall";
  const liftHead = thinking ? -1 : petted ? (mode === "purr" ? Math.sign(wave) : -1) :
    mode === "nod" || mode === "chest" ? wave :
    sad ? (mode === "slump" ? 4 : 2) : happy ? -1 : 0;
  const cat = kind === "cat", fur = cat ? "o" : "c", shade = cat ? "r" : "b";
  const drag = mode === "drag", grip = mode === "grip";
  const brace = mode === "brace", spring = mode === "spring", reaching = mode === "reachDown";
  const bumped = mode === "bump";
  const airborne = bumped || spring || reaching || ["wall","hop","fall","fly","glide","hover","flutter","flutterDown","drag"].includes(mode);
  const crouch = brace || mode === "coil" || mode === "land";
  const paw = (x,y,far=false) => stamp(x,y,far ? [".bbb.","bccc.","dddd."] : [".www.","wwwww","ccccc"]);

  function profileHead(x,hy) {
    stamp(x,hy,cat ? [
      "o...........o","oo.........oo","opo......oopo","oppoorroooppo","ooooorooooooo",
      "ooooorooooooo","ohoooooooooooo","oooooooooooooo","rooooooooowwww",
      "rooooooowwwwwnn","oooooowwwwwwwn","oooooowwwwnnn","oroooowwwwwww","..rrrooccww"
    ] : [
      "....ooooooo","..oohhhhhhho","..ochhhhhhhco",".occcccccccco",".occcccccccco",
      ".occccccccccc",".occccccccccc",".occccccccwwww",".occccccwwwwwnn",".occccccwwwwwnn",
      "..occcccwwwwwn","...occccwwnnn","....ooooccwpp","..........ppp"
    ]);
    if (!cat) stamp(x-2,hy+2+Math.sign(wave),["...bbb","..boobb",".boooob",".booobb","booobbb","boobbb","bbbbbd",".bbbd"]);
    eye(x+9,hy+5);
    if (cat) rect(x+5,hy+10,4,1,"b");
  }

  if (cat && (grip || mode === "wall")) {
    // Keep the head and short paws proportioned to rest/walk while hugging
    // the wall. Mirror this pose as a unit for the left wall.
    const shift = grip ? 0 : reach-4;
    if (!grip && reach < 3) {
      const lift = Math.min(2,reach);
      line(13+shift,22-lift,9+shift,24-lift,3,"r");
      line(9+shift,24-lift,6+shift,21-lift,3,"o");
      rect(5+shift,19-lift,3,3,"r");
      line(22+shift,20-lift,26+shift,18-lift,3,"r");
      stamp(26+shift,17-lift,["cc","wc","cc"]);
      line(15+shift,23-lift,11+shift,27-lift,3,"r");
      stamp(10+shift,27-lift,["ccc","bbb"]);
      stamp(12+shift,17-lift,[
        "...oooooooo...",
        "..ooooorooo...",
        ".oooroooooww..",
        ".ooooooooowww.",
        ".ooorooooowww.",
        "..ooooooooww..",
        "...rrrrrrrr..."
      ]);
      rect(20+shift,17-lift,6,2,"t");
      rect(24+shift,18-lift,2,2,"y");
      line(22+shift,21-lift,27+shift,20-lift,3,"o");
      stamp(27+shift,19-lift,["ww","wc","cc"]);
      line(16+shift,24-lift,13+shift,28-lift,3,"o");
      stamp(11+shift,28-lift,["www","ccc"]);
      profileHead(15+shift,4-lift);
    } else {
      const pull = grip && wave > 0 ? -1 : 0;
      const tailBob = grip ? -pull : 0;
      // Press the pads flush to col 31 so there is no outline gap at the wall.
      line(12+shift,26,7+shift,24+tailBob,3,"o");
      line(7+shift,24+tailBob,6+shift,16+tailBob,3,"o");
      rect(5+shift,14+tailBob,3,3,"r");
      stamp(12+shift,18,[
        "...ooooooooo...",
        "..oorroooowww..",
        ".oooooooooowww.",
        ".oorroooooowww.",
        ".oooooooooowww.",
        ".oooooooooowww.",
        ".oorroooooowww.",
        "..ooooooooowww.",
        "..oorroooooww..",
        "...ooooooooo...",
        "....rrrrrrr...."
      ]);
      // Shift both paws higher with angled legs so the body sags below them.
      stamp(29+shift,14,["wc","cc"]);
      stamp(29+shift,21,["wc","cc"]);
      line(24+shift,21+pull,29+shift,16+pull,3,"o");
      stamp(30+shift,15+pull,["ww","wp","ww","cc"]);
      line(23+shift,27+pull,29+shift,23+pull,3,"o");
      stamp(30+shift,22+pull,["ww","wp","ww","cc"]);
      rect(20+shift,18,6,2,"t");
      rect(22+shift,19,2,2,"y");
      profileHead(14+shift,5);
    }
  } else if (kind === "bird") {
    if (mode === "bank") {
      // Face the viewer between profiles, with the wings spread into the turn.
      const tip = 6+wave;
      for (let i=0;i<11;i++) {
        const top = Math.round(tip+(14-tip)*i/10);
        const depth = 2+Math.floor(i*.7);
        rect(i,top,1,depth,"u");
        rect(i,top+1,1,depth-2,"t");
        if (i%3) rect(i,top+2,1,depth-4,"a");
      }
      stamp(7,5,[
        "....uu..u","....uatuu","...uttaat","..utaaaaa",".utaaaaaa",
        ".taahhaaa","utaaaaaaa","utaaaaaww","utaaawwww","utaawwwww",
        "utaawwnnw",".taawwwww",".utawwwyy",".utwwwwwr","..twwwwww",
        "..twwwwww","..utwwwww","..utwcwww","...utwcww","....utcwc",
        ".....uvuu","......vuv","......vuu",".......vv"
      ]);
      eye(12,14);
      for (const row of grid) for (let i=0;i<16;i++) row[31-i] = row[i];
      return grid;
    }
    const y = brace ? 2 : airborne ? -2+(beat===2 || beat===3 ? 1 : 0) : 0;
    const wing = mode === "wiggle" || mode === "hearts" ? (wave>0 ? 1 : 2) : drag ? (beat<4 ? 1 : 0) : mode === "glide" ? 1 : mode === "hover" ? (beat<4 ? 1 : 2) :
      airborne || mode === "cheer" || mode === "confetti" ? [0,1,2,3,4,3,2,1][beat] : sad ? 4 : 2;
    if (walking) {
      // Plant one foot for seven pixels of travel while the other lifts,
      // passes under the body and reaches out for the next step.
      for (const [hip,phase] of [[17,frame],[19,(frame+7)%14]]) {
        const toe = hip+[4,3,2,1,0,-1,-2,-3,-3,-2,0,2,3,4][phase];
        const ground = phase<=7 ? 30 : phase===8 || phase>=12 ? 29 : 28;
        line(hip,25+y,toe,ground,2,"r");
        rect(toe-1,ground,phase>7 && phase<11 ? 3 : 5,1,hip===17 ? "r" : "y");
      }
    } else if (!airborne) {
      rect(14,26,2,5,"r"); rect(20,26,2,5,"r");
      rect(13,30,5,1,"y"); rect(19,30,5,1,"y");
    } else {
      if (drag || fall || bumped || mode === "flutterDown" && reach) {
        line(17,24,16+wave,29,2,"r"); line(22,24,22-wave,28,2,"r");
        rect(15+wave,29,4,1,"y"); rect(21-wave,28,4,1,"y");
      } else {
        line(17,25,14,27,2,"r"); line(22,25,19,27,2,"y");
      }
      if (wing < 2) stamp(7,2+wing*3,["uv","uuv.v",".uuvuv",".tuuuvv","..ttuuuv","...ttuuuv","....tuuuvv"]);
    }
    const tailY = y+19+(airborne ? -2 : walking ? 0 : Math.sign(wave));
    stamp(1,tailY,["uvv","uuuvvvv","vuttuuuvvv",".vvuuuuttuv","...vvvvvvv","..uuuuuvv",".vvvvvv"]);
    stamp(7,y+11,[
      "........tttttt","......ttaaaaattt","....tttaaaaaaaatt","...ttaaaaaaaaaaatt",
      "..ttaaaaaaaaaaaattt",".ttttaaaaaaaaaaaccc",".tttttaaaaaaaccwwww","tttttttaaaccwwwwwww",
      "uuutttttaccwwwwwwww","uuuuttttccwwwwwwwww","vuuuuuttccwwwwwwwwc",".vuuuuutccwwcwwcwwc",
      "..vuuuutcccwwccwwc","...vvuuucccwwwwcc",".....vvuuccccccc","........vvvvvv"
    ]);
    const headY = walking ? 5 : y+5+liftHead+(airborne ? 1 : beat===3 ? 1 : 0);
    stamp(11,headY,[
      "..uu......u","..uatu..utu","...uaattuau","....taaaaattt","..ttahhaaaattt",
      ".utaaaaaaaaaaat","utaaaaaaaaaaaat","utaaaaawwwwwwwtt","utaaaawwwwwwwwwt",
      "utaaawwwwwwwwwwt","utttawwwwwwwwwwt","..tttwwpppwwwww","....ttwwwwwwww",
      "......twwwwww"
    ]);
    eye(21,headY+8);
    if (petted) rect(18,headY+11,4,2,"p");
    stamp(26,headY+10, happy || drag ? ["yy","yyyy","pp","rrr"] : ["yy","yyyy","rrr"]);
    const wings = [
      ["u...u","au..tu","tau.ttu","utautatu",".utaatauu",".utaatatu","..utaaattu","...utaattuu","....utaattuu",".....utaattu","......uttuuu",".......vvvv"],
      ["uuuu","utttuuu","vuuaattuu","..vuuaattuu","uvvuuuaaatuu",".uuttttaaaatu","..vvuuuttaatu",".....vvuuuttu","........vvvv"],
      ["......ttttu","...tttaaaatu","uttaaaaaaattu",".uuuaaaaattu","...vuuatttu",".uuuutttuu","..vvuuuuu",".....vvv"],
      [".......ttu",".....ttaatu","....taaaatu","...taaaattu","..taaaattu",".tuuaattuu","tuuvuttuu","uv.vuuvv","v..uvv"],
      ["....tttu","...taaatu","..taaaatu",".taaaattu",".taaatttu","utaattuuv","utuuttuv","uuvutuv","uv.uuuv","v..uvv","...v"]
    ];
    stamp([5,4,5,7,9][wing], y+[6,12,17,18,18][wing], wings[wing]);
  } else {
    const jumping = spring || reaching || brace;
    const profile = bumped || walking || mode === "sniff" || dig || jumping;
    const low = crouch ? 3 : 0;
    const bob = running ? [-2,-2,-1,0,1,1,0,0,-1,-1,-2,-2][frame] : walking ? (frame%6 < 3 ? 1 : 0) : 0;
    const base = bumped ? 16 : jumping ? (brace ? 22 : 17) : profile ? 20+bob : 19+low;
    const tailX = (happy ? 4+wave : 3+Math.sign(wave));
    const tailY = bumped ? 11+wave : jumping ? base+(spring ? 5 : reaching ? -6 : -2) :
      running ? base+Math.sign(wave) : sad || fall ? 27+Math.sign(wave) : base-(cat ? 6 : 2)+wave;
    line(11,base+5,5,base+2,3,shade);
    line(5,base+2,tailX,tailY,3,fur);
    rect(tailX-1,tailY-1,3,2,cat ? "r" : "w");

    // Four offset footfalls. A planted paw travels one pixel backwards
    // per pixel of forward motion, then curls up and swings through.
    function step(front,far) {
      const hip = (front ? 21 : 10)+(far ? -1 : 0);
      if (bumped) {
        // The feet lag behind the torso, then spread to catch the ground.
        const toe = hip+(front ? 4 : 1)+(far ? -3 : 1);
        const foot = 23+(far ? -wave : wave)+(front ? -2 : 2);
        line(hip,base+3,toe,foot,3,far ? shade : fur);
        paw(toe-2,foot,far);
        return;
      }
      if (jumping) {
        // Back legs push off first, forepaws reach for the floor, then the
        // knees fold under the body to absorb the landing.
        const dx = brace ? (front ? 2 : -1) : spring ? (front ? 4 : -5) : (front ? 3 : -2);
        const foot = brace ? 28 : spring ? (front ? 21 : 26) : (front ? 28 : 23);
        const knee = hip+(front ? -1 : 2), toe = hip+dx+(far ? -1 : 0);
        line(hip,base+2,knee,base+5,3,far ? shade : fur);
        line(knee,base+5,toe,foot,3,far ? shade : fur);
        paw(toe-2,foot,far);
        return;
      }
      // A bounding stride has a suspended phase with both pairs extended,
      // followed by front contact, gathering the legs, then hind push-off.
      const stride = (frame+(far ? 1 : 0))%12;
      const spread = [6,6,5,3,0,-3,-4,-3,-1,2,4,5][stride];
      const phase = (frame+(far ? 6 : 0)+(front ? 4 : 0))%12;
      const dx = running ? (front ? spread : -spread) : walking ? [3,2,1,0,-1,-2,-3,-3,-2,0,2,3][phase] : (far ? -2 : 1);
      const foot = running ? 28-(front ? [4,3,1,0,0,0,2,4,5,5,5,5] : [4,5,5,4,3,2,1,0,0,0,1,3])[stride] :
        28-(walking ? [0,0,0,0,0,0,0,1,2,3,2,1][phase] : 0);
      const knee = hip+Math.round(dx/2)+(front ? -1 : 1);
      const color = far ? shade : fur;
      line(hip,base+2,knee,25,3,color);
      line(knee,25,hip+dx,foot+1,3,color);
      paw(hip+dx-2,foot,far);
    }
    if (profile) { step(false,true); step(true,true); }
    const left = profile ? 7 : 10;
    rect(left,base,16,7,shade);
    rect(left+1,base-2,14,8,fur);
    rect(left+3,base+5,12,3,shade);
    rect(left+5,base+4,10,3,"w");
    if (cat) {
      rect(left+3,base-1,2,4,"r"); rect(left+7,base-1,2,3,"r");
    } else rect(left+1,base,5,4,"o");
    if (profile) {
      step(false,false); step(true,false);
      rect(18,base-1,7,2,"t"); rect(22,base+1,2,2,"y");
      if (dig) {
        line(19,23,23+wave,28,3,fur); paw(21+wave,28);
        paw(19-wave,27,true);
      }
      const hy = bumped ? 4 : jumping ? (spring ? 3 : reaching ? 6 : 10) :
        7+bob+(running ? 2 : 0)+(walking ? 0 : (mode === "emerge" ? 0 : dig ? 7 : 5)+wave);
      profileHead(15,hy);
    } else {
      const side = mode === "shake" ? wave :
        drag || wash ? Math.sign(wave) : 0;
      const hy = 5+low+liftHead+(airborne ? -1 : frame===1 ? 1 : 0);
      rect(12,hy+16,12,2,"t"); rect(17,hy+18,3,2,"y");
      if (cat) {
        stamp(8+side,hy,[
          "o.................o","oo...............oo","opo.............opo","oppo...........oppo",
          "oppoooroorooroooppo","opooohrhooroorooopo","oooooohhooroooooooo","ooooooohhoooooooooo",
          "rooooooooooooooooor","rrooooooooooooooorr","ooooooooooooooooooo","rooooooooooooooooor",
          "ooopppowwwwwoopppoo",".oooowwwwnwwwwwooo.",".roowwwwnwnwwwwoor.","...rowwwwwwwwwor...",
          ".....rrcccccrr....."
        ]);
        rect(5+side,hy+12,5,1,"d"); rect(25+side,hy+12,5,1,"d");
        rect(6+side,hy+14,4,1,"d"); rect(25+side,hy+14,4,1,"d");
      } else {
        stamp(8+side,hy+2,[
          ".....ooooooo.....","...oohhhhhhhhoo..","..ohhhhhhhhhhhoo.",".oocccccwwcccccoo",
          "oocccccwwwccccccoo","occcccwwwwwcccccco","occcccwwwwwcccccco","occccwwwwwwwccccco",
          "occcwwwwwwwwwcccco","ocppwwwnnnwwwppcco","ooccwwwnnnwwwwccoo",".oocwwwwnwwwwccoo",
          "..oowwnnwnnwwwoo","....oowpppwwwo",".......ppp"
        ]);
        const ear = ["..bbb.",".boobb","boooob","booobb","boobbb","bbbbbd","bbbbbd","bbbbd.",".bbd.."];
        stamp(5+side,hy+4,ear);
        stamp(24+side,hy+4,ear.map(row=>[...row].reverse().join("")));
      }
      eye(12+side,hy+8); eye(22+side,hy+8);
      if (cat) rect(16+side,hy+12,3,1,"d");
      if (petted) {
        rect(10,hy+11,4,1,"p"); rect(22,hy+11,4,1,"p");
      }
      if (happy) stamp(16+side,hy+13,["nnn","npn",".p."]);
      if (wash) {
        // Paw lick, ear rub, chest wash, and a tongue swept over the nose.
        const tongue = 1+Math.max(0,wave);
        paw(10,28); paw(20,28);
        if (mode === "nose") {
          stamp(16+side+Math.sign(wave),hy+12-tongue,[".pp","ppp","ppp",".pp"]);
        } else if (mode === "chest") {
          line(17+side,hy+15,17+wave,hy+17+tongue,2,"p");
          paw(11,24); paw(19,24);
        } else {
          const rub = mode === "wash" && beat>=3;
          const px = rub ? 9 : 15+side, py = rub ? 12+wave*2 : 21;
          line(12,26,px,py,4,fur);
          paw(px-2,py);
          if (!rub) line(17+side,hy+14,16+side,hy+15+tongue,2,"p");
        }
      } else if (fall) {
        const h = 21+wave;
        line(13,23,6,h,3,fur); line(22,23,28,h-wave,3,fur);
        paw(4,h-1); paw(26,h-wave-1);
        paw(9,26+Math.sign(wave)); paw(21,26-Math.sign(wave));
      } else if (happy && mode !== "nod") {
        // One planted forepaw, a slow paw wave and a wagging tail.
        line(13,23,12,28,4,fur);
        paw(10,28); paw(20,28,true);
        const high = mode === "cheer" || mode === "confetti";
        const tip = high ? 17+wave : 23+Math.sign(wave);
        line(22,24,26,24,4,fur);
        line(26,24,27+Math.sign(wave),tip,3,fur);
        paw(25+Math.sign(wave),tip);
      } else {
        const lift = drag ? wave : 0;
        const feet = airborne ? 26 : 28;
        line(13,23,12-lift,feet+lift,4,fur); line(22,23,22+lift,feet-lift,4,fur);
        paw(10-lift,feet+lift); paw(20+lift,feet-lift);
      }
    }
  }

  // One-pixel shared contour around the assembled silhouette.
  for (let y=0;y<32;y++) for (let x=0;x<32;x++) {
    if (grid[y][x] !== ".") continue;
    const adjacent = [grid[y][x-1],grid[y][x+1],grid[y-1]?.[x],grid[y+1]?.[x]];
    if (adjacent.some(c => c && c !== "." && c !== "k")) grid[y][x] = "k";
  }
  return grid;
}

// The settings icon and the animated canvas use exactly the same artwork.
function petArt(kind) {
  const paths = {};
  petPixels(kind,"rest",0).forEach((row,y) => row.forEach((color,x) => {
    if (color !== ".") paths[color] = (paths[color] || "")+`M${x} ${y}h1v1h-1z`;
  }));
  return `<svg viewBox="0 0 32 32" shape-rendering="crispEdges" aria-hidden="true">${Object.entries(paths)
    .map(([c,path]) => `<path fill="${petColors[c]}" d="${path}"/>`).join("")}</svg>`;
}

function pixelRenderer(canvas, kind) {
  const ctx = canvas.getContext("2d");
  const fx = canvas.nextElementSibling?.getContext("2d");
  let previous;
  return (mode, time, elapsed, distance, reduced, duration, facing, stars) => {
    const fps = mode === "rest" ? 2 : ["ponder","curious"].includes(mode) ? 4 :
      ["nuzzle","purr","nod","wiggle","hearts","confetti","cheer","grip"].includes(mode) ? 6 :
      mode === "fly" ? 28 : mode === "fall" || mode === "flutterDown" ? 20 : 12;
    const cycle = mode === "run" ? Math.floor(distance/3)%12 : mode === "walk" ?
      Math.floor(distance)%(kind==="bird" ? 14 : 12) : Math.floor(time*fps)%8;
    const reach = mode === "grip" ? 4 : mode === "wall" ? Math.round(4*elapsed/duration) :
      mode === "flutterDown" && elapsed/duration>.65 ? 1 : 0;
    const blink = !reduced && time%4.5 < .12;
    const lift = mode === "peek" ? Math.max(0,Math.min(1,(elapsed-.46)/1.39)) :
      mode === "emerge" ? Math.max(0,Math.min(1,(elapsed-.15)/1.44)) :
      mode === "dig" ? Math.max(0,Math.min(1,(duration-elapsed)/1.48)) : 1;
    const offset = Math.round(32*(1-lift*lift*(3-2*lift)));
    const effect = stars ? "stars" : ["ponder","curious","hover","flutter"].includes(mode) ? "thought" :
      mode === "emerge" ? "dig" :
      ["purr","nuzzle"].includes(mode) && elapsed >= .32 ? "pat" : ["dig","hearts","confetti","sob","cheer","tear"].includes(mode) ? mode : "";
    const key = [mode,cycle,blink,offset,reach,elapsed>.18,effect,facing,effect && Math.floor(time*20)].join("/");
    if (key === previous) return;
    previous = key;
    ctx.clearRect(0,0,32,32);
    petPixels(kind,mode,cycle,blink,reach).forEach((row,y) => row.forEach((color,x) => {
      if (color === ".") return;
      ctx.fillStyle = petColors[color];
      ctx.fillRect(x,y+offset,1,1);
    }));
    // Kick soil out before the ears appear, then settle it as the paws land.
    const depth = mode === "emerge" ? 32*(1-Math.min(1,elapsed*4,(duration-elapsed)*3)) : offset;
    if (fx) drawPetEffects(fx,effect,time,facing,depth);
    if (mode === "peek" && offset > 4) {
      for (const x of elapsed > .18 ? [10,20] : [10]) {
        ctx.fillStyle = petColors.k;
        ctx.fillRect(x-1,28,7,4); ctx.fillRect(x,27,5,1);
        ctx.fillStyle = petColors.w;
        ctx.fillRect(x,29,5,3); ctx.fillRect(x+1,28,3,1);
        ctx.fillStyle = petColors.c;
        ctx.fillRect(x+1,31,1,1); ctx.fillRect(x+3,31,1,1);
      }
    }
  };
}

// This larger, transparent layer leaves room above the ears and behind the paws.
function drawPetEffects(ctx, effect, time, facing, depth) {
  ctx.clearRect(0,0,48,48);
  const dot = (x,y,w,h,color) => {
    ctx.fillStyle = petColors[color];
    ctx.fillRect(Math.round(x),Math.round(y),w,h);
  };
  if (effect === "thought") {
    const shift = Math.round(Math.sin(time*2));
    dot(34,14+shift,2,2,"c"); dot(37,11+shift,3,3,"w");
    dot(34,4+shift,12,6,"d"); dot(35,3+shift,10,8,"d"); dot(35,4+shift,10,6,"w");
    for (let i=0;i<3;i++) if (i<=Math.floor(time*3)%4) dot(37+i*3,7+shift,1,1,"k");
  } else if (effect === "pat") {
    const x = 25+Math.sin(time*4)*4, y = 10+2*Math.cos(time*4);
    dot(x,y,2,2,"p"); dot(x+3,y,2,2,"p"); dot(x,y+1,5,2,"p");
    dot(x+1,y+3,3,1,"p"); dot(x+2,y+4,1,1,"r");
  } else if (effect === "stars") {
    for (let i=0;i<3;i++) {
      const t = time*7+i*Math.PI*2/3;
      const x = 24+13*Math.cos(t), y = 12+3*Math.sin(t);
      dot(x-2,y,5,1,"y"); dot(x,y-2,1,5,"y"); dot(x-1,y-1,3,3,"h"); dot(x,y,1,1,"w");
    }
  } else if (effect === "dig") {
    const fade = Math.max(0,1-depth/32);
    for (let i=0;i<12;i++) {
      const t = (time*1.7+i*.37)%1;
      const x = 24+facing*(8-31*t), y = 46-4*t*(1-t)*(9+i%4*3)*fade;
      dot(x,y,2+i%2,2,i%2 ? "b" : "d"); dot(x,y,1,1,"o");
    }
    for (let i=0;i<9;i++) {
      const h = Math.round((2+i%3)*Math.min(1,fade*3));
      dot(10+i*3,48-h,4,h,i%2 ? "d" : "b");
    }
  } else if (effect === "hearts") {
    for (let i=0;i<3;i++) {
      const t = (time*.8+i/3)%1;
      const x = 11+i*11+Math.sin(t*7)*2, y = 18-t*15;
      dot(x,y,2,2,"p"); dot(x+3,y,2,2,"p"); dot(x,y+1,5,2,"p");
      dot(x+1,y+3,3,1,"p"); dot(x+2,y+4,1,1,"r");
    }
  } else if (effect === "confetti" || effect === "cheer") {
    for (let i=0;i<(effect === "cheer" ? 4 : 15);i++) {
      const t = (time*1.2+i*.27)%1;
      dot(24+(i%2 ? 1 : -1)*(5+t*(14+i%5)), 18-56*t*(1-t)+i%4, 2,1+i%2,["p","y","a"][i%3]);
    }
  } else if (effect === "sob" || effect === "tear") {
    for (const side of effect === "sob" ? [-1,1] : [1]) {
      const t = (time*2.6)%1;
      dot(24+side*(12+6*t),29+12*t*t,2,3,"a");
    }
  }
}

const petStyles = `
  :host { all:initial; position:fixed; top:0; left:0; margin:0; padding:0; border:0;
    overflow:visible; z-index:80; touch-action:none; cursor:grab; user-select:none }
  :host(:active) { cursor:grabbing }
  canvas { display:block; width:100%; height:100%; image-rendering:pixelated;
    transform-origin:50% 100%; pointer-events:none }
  .fx { position:absolute; width:150%; height:150%; bottom:0; left:-25% }
  .dropmenu { position:fixed; inset:auto; margin:0; width:144px; max-width:calc(100vw - 32px);
    max-height:calc(100vh - 32px); overflow:auto; padding:7px;
    background:var(--ba-pet-bg,var(--cardbg,var(--ba-bg,#fffdf7)));
    color:var(--ba-pet-fg,var(--fg,var(--ba-fg,#242420)));
    border:1px solid var(--ba-pet-line,var(--line,var(--ba-line,#d4d4ca)));
    border-radius:var(--ba-pet-radius,var(--radius2,8px));
    box-shadow:0 12px 40px var(--ba-pet-shadow,#0002);
    font:500 14px var(--ba-pet-font,"DM Sans",sans-serif); cursor:default }
  .dropmenu div { display:grid; grid-template-columns:repeat(3,1fr); gap:4px;
    padding-bottom:7px; margin-bottom:5px;
    border-bottom:1px solid var(--ba-pet-line,var(--line,var(--ba-line,#d4d4ca))) }
  .dropmenu button { display:flex; align-items:center; justify-content:center; height:35px;
    padding:0; border:0; border-radius:5px; color:inherit; background:none; cursor:pointer; font:inherit }
  .dropmenu button:is(:hover,:focus-visible) {
    background:var(--ba-pet-tint,var(--tint,var(--ba-btn,#eee))); outline:0 }
  .dropmenu button[aria-checked=true] { font-weight:750;
    color:var(--ba-pet-accent-text,var(--ba-pet-accent,var(--hot,var(--ba-accent,#ff4529))));
    background:color-mix(in srgb,var(--ba-pet-accent,currentColor) 12%,transparent);
    box-shadow:inset 0 -3px var(--ba-pet-accent,currentColor) }
  .dropmenu button[data-value=remove] { width:100%; gap:8px; height:33px }
  .dropmenu button[data-value=remove]:is(:hover,:focus-visible) {
    background:color-mix(in srgb,var(--ba-pet-danger,#e64a38) 12%,transparent);
    color:var(--ba-pet-danger,#e64a38) }
  .dropmenu svg { width:16px; height:16px; fill:none; stroke:currentColor; stroke-width:1.75;
    stroke-linejoin:round; stroke-linecap:round }
  span { position:absolute; z-index:1; width:max-content; max-width:158px;
    border:1px solid var(--ba-pet-line,var(--line,var(--ba-line,#d3d4ca)));
    padding:7px 11px;
    background:var(--ba-pet-bg,var(--cardbg,var(--ba-panel,var(--ba-bg,#fffef9))));
    color:var(--ba-pet-fg,var(--fg,var(--ba-fg,#191a18)));
    border-radius:var(--ba-pet-radius,var(--radius2,10px));
    box-shadow:0 4px 14px var(--ba-pet-shadow,rgb(0 0 0 / 16%));
    font:500 13px/1.35 var(--ba-pet-font,var(--f,"DM Sans",sans-serif));
    text-align:center; pointer-events:none }
`;
