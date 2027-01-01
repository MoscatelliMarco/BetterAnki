const xpRanks = [
  "Scout", "Guide", "Mentor", "Captain", "Chief", "Commander",
  "Governor", "Consul", "Senator", "Tribune", "Praetor", "Prefect",
  "Chancellor", "Marshal", "Grand Marshal", "Baron", "Viscount", "Earl",
  "Marquess", "Duke", "Grand Duke", "Prince", "Regent", "Monarch", "Emperor"
];

// Each outfit uses a shoulder silhouette, a vermilion accent and a paper cutout.
// Keep the shapes broad enough to read in the 56px rank slider.
const tunic = "M3 86A41 26 0 0 1 85 86Z";
const uniform = "M4 86 9 69 30 60H58L79 69 84 86Z";
const robe = "M3 86 15 68 33 59H55L73 68 85 86Z";
const mantle = "M2 86Q5 67 22 64L20 54 44 64 68 54 66 64Q83 67 86 86Z";
const rankOutfits = {
  Scout: [tunic, "M28 61H60L44 74ZM41 72H47L50 83 44 80 38 83Z"],
  Guide: [tunic, "M22 64 32 60 64 86H47Z", "M39 61H56L48 68Z"],
  Mentor: [robe, "M28 61 36 59 44 72 52 59 60 61 44 84Z", "M36 59H52L44 72Z"],
  Captain: [uniform, "M8 70 27 62V69L6 77ZM80 70 61 62V69L82 77Z", "M33 60H55L44 76Z"],
  Chief: [uniform, "M23 63 44 74 65 63 71 66 44 83 17 66Z", "M34 60H54L44 69Z"],
  Commander: [uniform, "M29 60H40V86H34ZM48 60H59L54 86H48Z", "M10 72 25 66V72L8 78ZM78 72 63 66V72L80 78Z"],
  Governor: [robe, "M20 66 31 60 67 86H47Z", "M52 60H58L46 71 42 68Z"],
  Consul: [tunic, "M25 61 44 84 63 61Z", "M10 80 14 74H19L15 80ZM19 80 23 74H28L24 80Z"],
  Senator: [robe, "M55 59 68 66 34 86H14Z", "M24 64 30 61 42 71 37 74Z"],
  Tribune: [uniform, "M9 69 30 60 21 86H4Z", "M34 60H54L44 72ZM61 70H73V75H61Z"],
  Praetor: [robe, "M17 67 28 61 44 78 60 61 71 67 53 86H35Z", "M37 60H51L44 71Z"],
  Prefect: [uniform, "M8 71 27 62 32 68 6 79ZM80 71 61 62 56 68 82 79Z", "M40 61H48V86H40Z"],
  Chancellor: [mantle, "M37 61H51L48 70 53 86H35L40 70Z", "M21 57 37 63 34 78ZM67 57 51 63 54 78Z"],
  Marshal: [uniform, "M58 60 70 65 39 86H20Z", "M11 70 25 64V71L9 77ZM54 80 58 74H64L60 80Z"],
  "Grand Marshal": [uniform, "M8 70 30 59V69L5 80ZM80 70 58 59V69L83 80ZM44 70 51 77 44 84 37 77Z", "M31 60H38L44 67 50 60H57L44 74Z"],
  Baron: [mantle, "M21 55 44 65 67 55 56 74 44 69 32 74Z", "M41 70H47V86H41Z"],
  Viscount: [robe, "M26 62H36L44 80 52 62H62L51 86H37Z", "M15 68 24 64 19 80ZM73 68 64 64 69 80Z"],
  Earl: [mantle, "M20 55 37 62 27 86H14L26 66ZM68 55 51 62 61 86H74L62 66Z", "M44 65 51 73 44 81 37 73Z"],
  Marquess: [mantle, "M25 61Q44 84 63 61L67 67Q44 94 21 67Z", "M35 61H53L44 70Z"],
  Duke: [mantle, "M31 61H57L44 86Z", "M12 72 23 66 30 86H22ZM76 72 65 66 58 86H66Z"],
  "Grand Duke": [mantle, "M21 55 44 65 67 55 59 70 44 77 29 70ZM44 73 51 80 44 86 37 80Z", "M13 71 22 68 30 86H22ZM75 71 66 68 58 86H66Z"],
  Prince: [robe, "M14 69 30 60 44 78 58 60 74 69 61 71 50 86H38L27 71Z", "M44 61 50 67 44 73 38 67Z"],
  Regent: [mantle, "M23 57 38 63 34 86H15L29 69ZM65 57 50 63 54 86H73L59 69Z", "M44 63 49 72 44 82 39 72Z"],
  Monarch: [mantle, "M20 54 44 64 68 54 64 65 44 75 24 65ZM36 76H52L57 86H31Z", "M44 64 51 71 44 78 37 71Z"],
  Emperor: [mantle, "M20 54 44 65 68 54 65 65 84 86H65L53 72 44 86 35 72 23 86H4L23 65Z", "M44 62 53 70 44 79 35 70Z"]
};

// Geometric busts share the decks' ink, paper and vermilion palette.
function leaderArt(rank) {
  if (prefs.design === "still") return "";
  const headgear = [
    "M18 29 47 12 70 29Z",
    "M9 29 44 10 79 29Z",
    "M8 19 44 6 80 19 44 31Z",
    "M21 27 14 12 74 12 67 27Z",
    "M18 27V15L44 5 70 15V27Z",
    "M17 27 24 11H64L71 27ZM44 11V2L54 11Z",
    "M14 27 20 9 44 19 68 9 74 27Z",
    "M14 27V8L32 18 44 4 56 18 74 8V27Z",
    "M19 27V18L44 5 69 18V27ZM38 18H50L44 12Z",
    "M16 27V18H72V27ZM25 15A19 13 0 0 1 63 15Z",
    "M18 27V17L30 6H58L70 17V27ZM35 17H53L44 10Z",
    "M14 27 8 13 34 19 44 3 54 19 80 13 74 27Z",
    "M16 27 8 6 31 16 44 2 57 16 80 6 72 27Z",
    "M18 27V14H70V27ZM44 12 33 2H55Z",
    "M15 27 6 8 34 15 44 1 54 15 82 8 73 27ZM44 23 48 17 40 17Z",
    "M16 27V19H72V27ZM16 16V9H23V16ZM40 16V5H48V16ZM65 16V9H72V16Z",
    "M16 27 10 5 27 17 34 9 44 18 54 9 61 17 78 5 72 27Z",
    "M16 27V10H26V18H39V4H49V18H62V10H72V27Z",
    "M14 27 8 12 24 18 29 4 44 17 59 4 64 18 80 12 74 27Z",
    "M13 27V8L25 16 32 4 44 16 56 4 63 16 75 8V27ZM38 22H50L44 18Z",
    "M12 27 4 7 28 15 44 1 60 15 84 7 76 27ZM44 22 51 15 44 8 37 15Z",
    "M14 27V7L24 15 33 3 44 13 55 3 64 15 74 7V27ZM24 23H64V19H24Z",
    "M15 27V5L29 17 36 6 44 17 52 6 59 17 73 5V27Z",
    "M13 27 5 4 26 17 44 0 62 17 83 4 75 27Z",
    "M12 27 4 5 22 17 27 3 38 14 44 0 50 14 61 3 66 17 84 5 76 27Z"
  ];
  const [coat, accent, trim] = rankOutfits[xpRanks[rank]];
  return vector("88 88", `
    <circle cx="44" cy="48" r="37" fill="var(--tint)"/>
    <path d="${coat}" fill="var(--art)"/>
    <path d="${accent}" fill="var(--paint)"/>
    ${trim ? `<path d="${trim}" fill="var(--paper)"/>` : ""}
    <circle cx="44" cy="42" r="20" fill="var(--art)"/>
    <path d="M44 28V62Q61 59 61 42V28Z" fill="var(--paper)"/>
    <path d="M44 28V48H51Z" fill="var(--paint)"/>
    <circle cx="54" cy="39" r="2" fill="var(--art)"/>
    <path d="${headgear[rank]}" fill="var(--paint)"/>
  `, "leaderArt");
}

function xpMeter(value, max, label) {
  return `<progress aria-label="${esc(label)}" max="${max}" value="${Math.min(value, max)}"></progress>`;
}

const levelsPerRank = 5;

function currentRank() {
  return Math.min(Math.floor(data.xp.level / levelsPerRank), xpRanks.length - 1);
}

function rankSlider() {
  const current = currentRank();
  const arrow = (step, icon) => `<button data-rank-step="${step}" aria-label="${t(step < 0 ? "Previous rank" : "Next rank")}">${ic(icon)}</button>`;
  return `<div class="rankSlider">
    ${arrow(-1, "left")}
    <div class="rankTrack" tabindex="0">
      ${xpRanks.map((name, index) => `
        <div class="rankTile ${index > current ? "locked" : ""}" aria-current="${index === current}">
          ${leaderArt(index)}
          <strong>${t(name)}</strong>
          <span>${t("Level")} ${index * levelsPerRank}</span>
        </div>`).join("")}
    </div>
    ${arrow(1, "right")}
  </div>`;
}

function setupRankSlider(dialog) {
  const track = dialog.querySelector(".rankTrack");
  const [previous, next] = dialog.querySelectorAll("[data-rank-step]");
  function updateArrows() {
    previous.disabled = track.scrollLeft < 1;
    next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 1;
  }
  let frame;
  let destination;
  let drag;
  function stopSlide() {
    cancelAnimationFrame(frame);
    frame = undefined;
    track.style.scrollSnapType = "";
  }
  function slideTo(target) {
    const from = track.scrollLeft;
    destination = Math.max(0, Math.min(target, track.scrollWidth - track.clientWidth));
    cancelAnimationFrame(frame);
    if (destination === from || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      stopSlide();
      track.scrollLeft = destination;
      return;
    }
    track.style.scrollSnapType = "none";
    let start;
    function slide(now) {
      start ??= now;
      const progress = Math.min(1, (now - start) / 200);
      const eased = progress * progress * (3 - 2 * progress);
      track.scrollLeft = from + (destination - from) * eased;
      if (progress === 1) stopSlide();
      else frame = requestAnimationFrame(slide);
    }
    frame = requestAnimationFrame(slide);
  }
  function nearestSnap() {
    const trackRect = track.getBoundingClientRect();
    const center = trackRect.left + trackRect.width / 2;
    let best = track.scrollLeft;
    let bestDistance = Infinity;
    for (const tile of track.children) {
      const rect = tile.getBoundingClientRect();
      const distance = rect.left + rect.width / 2 - center;
      if (Math.abs(distance) < Math.abs(bestDistance)) {
        bestDistance = distance;
        best = track.scrollLeft + distance;
      }
    }
    return best;
  }
  function endDrag(event) {
    if (!drag || event.pointerId !== drag.id) return;
    const { id, snap } = drag;
    drag = undefined;
    track.classList.remove("dragging");
    if (track.hasPointerCapture(id)) track.releasePointerCapture(id);
    if (!snap) return stopSlide();
    slideTo(nearestSnap());
  }
  for (const button of [previous, next]) {
    button.onclick = () => {
      const tileWidth = track.firstElementChild.getBoundingClientRect().width;
      const position = Math.round((frame === undefined ? track.scrollLeft : destination) / tileWidth);
      slideTo((position + Number(button.dataset.rankStep)) * tileWidth);
    };
  }
  track.onpointerdown = event => {
    if (event.button !== 0 || event.ctrlKey || !event.isPrimary || event.pointerType === "touch") return;
    const snap = frame !== undefined;
    stopSlide();
    track.style.scrollSnapType = "none";
    track.classList.add("dragging");
    track.setPointerCapture(event.pointerId);
    drag = { id: event.pointerId, x: event.clientX, scrollLeft: track.scrollLeft, snap };
  };
  track.onpointermove = event => {
    if (!drag || event.pointerId !== drag.id) return;
    const dx = event.clientX - drag.x;
    if (dx !== 0) drag.snap = true;
    track.scrollLeft = drag.scrollLeft - dx;
  };
  track.onpointerup = endDrag;
  track.onpointercancel = endDrag;
  track.onlostpointercapture = endDrag;
  track.onscroll = updateArrows;
  const observer = new ResizeObserver(updateArrows);
  observer.observe(track);
  dialog.addEventListener("close", () => {
    drag = undefined;
    track.classList.remove("dragging");
    stopSlide();
    observer.disconnect();
  }, { once: true });
  track.querySelector('[aria-current="true"]').scrollIntoView({ container: "nearest", block: "nearest", inline: "center" });
  updateArrows();
}

function challengeRow(daily, label, historical = false) {
  const { kind, target, progress, bonus } = daily;
  const task = t({
    new: "Study {n} new cards",
    reviews: "Complete {n} reviews",
    practice: "Complete {n} learning or relearning steps",
    minutes: "Study for {n} minutes"
  }[kind]).replace("{n}", fmt(target));
  const done = progress >= target;
  return `<span class="xpInfo xpDaily${done ? " completed" : ""}">
      <span class="xpLine">${label}<b>${historical && !done ? "0" : "+" + bonus} XP</b></span>
      <strong>${task}</strong>
      ${xpMeter(progress, target, task)}
      <span class="xpLine">${fmt(progress)} / ${fmt(target)}${done ? `<b>${ic("check")}${t("Completed")}</b>` : ""}</span>
    </span>`;
}

function xpPanel() {
  if (!prefs.showXP || !data.xp) return "";
  const { level, total, floor, next, daily } = data.xp;
  const rank = currentRank();
  const title = t(xpRanks[rank]);
  return `<section class="xpPanel">
    <button data-xp aria-haspopup="dialog">
      ${leaderArt(rank)}
      <span class="xpInfo">
        <span class="xpLine">${t("Level")} ${fmt(level)}<b>${fmt(total)} XP ${ic("up")}</b></span>
        <strong>${title}</strong>
        ${xpMeter(total - floor, next - floor, title)}
        <span>${t("{n} XP to next level").replace("{n}", fmt(next - total))}</span>
      </span>
    </button>
    <button data-challenges aria-haspopup="dialog">
      ${challengeRow(daily, t("Daily challenge"))}
    </button>
  </section>`;
}

function showXP() {
  const { points, rates, total, completed } = data.xp;
  const labels = { new: "New cards", reviews: "Reviews", learning: "Learning",
    relearning: "Relearning", challenges: "Daily challenges" };
  const dialog = $("#popup");
  dialog.innerHTML = `<div class="xpBreakdown">
    <div class="line"><h3>${t("XP breakdown")}</h3>
      <button data-dismiss aria-label="${t("Close")}">${ic("close")}</button></div>
    <p>${t("All time · This profile")}</p>
    ${rankSlider()}
    ${Object.entries(labels).map(([key, label]) => {
      const rate = rates[key];
      const detail = key === "challenges"
        ? t("{n} completed").replace("{n}", fmt(completed))
        : `${fmt(points[key] / rate)} × ${rate} XP`;
      return `<div class="xpLine"><span>${t(label)}<small>${detail}</small></span>
        <b>${fmt(points[key])} XP</b></div>`;
    }).join("")}
    <div class="xpLine"><strong>${t("Total")}</strong><b>${fmt(total)} XP</b></div>
  </div>`;
  dialog.showModal();
  setupRankSlider(dialog);
}

function showChallenges() {
  const dialog = $("#popup");
  dialog.innerHTML = `<div class="line"><h3>${t("Daily challenges")}</h3>
    <button data-dismiss aria-label="${t("Close")}">${ic("close")}</button></div>
    <div class="challengeList" tabindex="0">
      <div role="status"></div>
    </div>`;
  const list = dialog.querySelector(".challengeList");
  const status = list.lastElementChild;
  const dates = new Intl.DateTimeFormat(locale(), { dateStyle: "medium" });
  let before, loading = false;
  async function loadPage() {
    if (loading || before === null) return;
    const requestedBefore = before;
    loading = true;
    status.textContent = t("Loading…");
    try {
      const page = await rpc("challenges", { before: requestedBefore });
      if (!dialog.open || !list.isConnected) return;
      status.insertAdjacentHTML("beforebegin", page.days.map((day, index) =>
        challengeRow(day, dates.format(new Date(day.date + "T12:00:00")), !(!requestedBefore && index === 0))
      ).join(""));
      before = page.before;
      status.textContent = list.firstElementChild === status ? t("No past challenges") : "";
    } catch {
      status.innerHTML = `<button>${t("Retry")}</button>`;
      status.firstElementChild.onclick = loadPage;
    } finally {
      loading = false;
    }
  }
  list.onscroll = () => {
    if (list.scrollHeight - list.scrollTop - list.clientHeight < 180) loadPage();
  };
  dialog.showModal();
  loadPage();
}
