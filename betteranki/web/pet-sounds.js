// One low-volume Web Audio mix for the dashboard and the native reviewer.
// Generate the short cues locally so no samples need downloading or decoding.
const petAudio = (() => {
  let context, last = -Infinity, lastComment = -Infinity;
  function unlock() {
    if (!window.AudioContext) return;
    try {
      context ??= new AudioContext({latencyHint:"interactive"});
      if (context.state === "suspended") context.resume().catch(() => {});
    } catch { /* Audio devices are optional. */ }
  }
  function gesture() {
    if (prefs.petSounds && prefs.showPet && context?.state !== "running") unlock();
  }
  window.addEventListener("pointerdown",gesture,true);
  window.addEventListener("keydown",gesture,true);
  function stop() {
    context?.close().catch(() => {});
    context = null;
    last = lastComment = -Infinity;
  }
  function play([kind,cue]) {
    if (!prefs.petSounds || !prefs.showPet || (prefs.browser && document.hidden)) return;
    const now = performance.now();
    const comment = ["good","great","hard","sad"].includes(cue);
    if (now-last < 300 || (comment && now-lastComment < 8000)) return;
    if (!context) unlock();
    if (!context || context.state !== "running") return;
    last = now;
    if (comment) lastComment = now;
    const start = context.currentTime+.004;
    const pitch = kind === "bird" ? 1.65 : kind === "dog" ? .75 : 1;
    function note(offset,from,to,length,volume=.05,type="sine") {
      const tone = context.createOscillator(), gain = context.createGain();
      const at = start+offset;
      tone.type = type;
      tone.frequency.setValueAtTime(from*pitch,at);
      tone.frequency.exponentialRampToValueAtTime(to*pitch,at+length);
      gain.gain.setValueAtTime(0,at);
      gain.gain.linearRampToValueAtTime(volume,at+.008);
      gain.gain.exponentialRampToValueAtTime(.0001,at+length);
      tone.connect(gain).connect(context.destination);
      tone.start(at);
      tone.stop(at+length+.01);
    }
    switch (cue) {
      case "spin":
        note(0,240,65,.14,.09,"triangle");
        [830,1230,990,1480].forEach((hz,i) => note(.045+.075*i,hz,hz*.83,.14,.036));
        break;
      case "dig": {
        const noise = context.createBuffer(1,Math.floor(context.sampleRate*.14),context.sampleRate);
        const samples = noise.getChannelData(0);
        for (let i=0;i<samples.length;i++) samples[i]=(Math.random()*2-1)*(1-i/samples.length)**3;
        for (let i=0;i<4;i++) {
          const scratch = context.createBufferSource(), filter = context.createBiquadFilter();
          scratch.buffer = noise;
          filter.type = "bandpass";
          filter.frequency.value = 650+(i%2)*320;
          const gain = context.createGain();
          gain.gain.value = .085;
          scratch.connect(filter).connect(gain).connect(context.destination);
          scratch.start(start+i*.155);
          note(i*.155,145,65,.085,.045);
        }
        break;
      }
      case "pat":
        note(0,315,470,.17,.052,"triangle");
        note(.095,440,555,.2,.04);
        break;
      case "pickup": note(0,280,610,.115); break;
      case "land": note(0,170,65,.125,.065,"triangle"); break;
      case "away": note(0,410,85,.22,.06); break;
      case "good": case "great":
        (cue === "great" ? [523,659,784,1047] : [523,784]).forEach((hz,i) =>
          note(i*.09,hz*.95,hz,.22,.046,"triangle"));
        break;
      case "hard": case "sad":
        note(0,470,380,.24);
        note(.14,390,cue === "sad" ? 200 : 310,.31,.05,"triangle");
        break;
    }
  }
  return {unlock,stop,play};
})();
