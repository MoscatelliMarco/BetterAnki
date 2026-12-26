function dropdown(key, value, choices) {
  const label = s => (key === "model" ? esc(s) : t(s));
  return `<div class="dropdown"><button class="range${key === "size" ? " miniLink" : ""}" data-drop="${key}" aria-expanded="false"><span>${label(
    choices.find(([id]) => id === value)?.[1]
  )}</span>${ic("right")}</button>
 <div class="dropmenu" popover="manual" hidden>${choices
   .map(
     ([id, text]) =>
       `<button data-choice="${id}" class="${id === value ? "selected" : ""}">${label(text)}</button>`
   )
   .join("")}</div></div>`;
}
function positionMenu(menu) {
  const box = menu.previousElementSibling.getBoundingClientRect();
  const gap = 8;
  const zoom = menu.currentCSSZoom || 1;
  // Popovers escape dialog clipping. Keep Settings menus inside the scrolling pane.
  const pane = menu.closest("#preferences .settings");
  const bounds = pane?.getBoundingClientRect();
  const header = pane?.querySelector(".vHeader")?.getBoundingClientRect();
  const top = Math.max(bounds?.top ?? 0, header?.bottom ?? 0);
  const bottom = bounds?.bottom ?? innerHeight;
  if (pane && (box.top < top || box.bottom > bottom)) return closeMenus();
  const width = ((bounds?.width ?? innerWidth) - 2 * gap) / zoom;
  menu.style.minWidth = Math.min(width, Math.max(box.width / zoom, menu.closest(".browseFooter") ? 124 : 165)) + "px";
  menu.style.maxWidth = Math.min(width, 400) + "px";
  menu.style.maxHeight = "";
  const above = box.top - top - 2 * gap;
  const below = bottom - box.bottom - 2 * gap;
  const up = menu.offsetHeight * zoom > below && above > below;
  const room = up ? above : below;
  if (pane && room < 40 * zoom) return closeMenus();
  if (room >= 40) menu.style.maxHeight = Math.min(290, room / zoom) + "px";
  const widthPx = menu.offsetWidth * zoom;
  let left = menu.closest(".editor, .sortbar") ? box.left : box.right - widthPx;
  if (bounds) left = Math.max(bounds.left + gap, Math.min(left, bounds.right - widthPx - gap));
  placePopup(menu, box, left, up, gap);
}
function toggleMenu(trigger) {
  const menu = trigger.nextElementSibling;
  const show = menu.hidden;
  closeMenus();
  hideDay();
  if (!show) return;
  trigger.setAttribute("aria-expanded", "true");
  menu.hidden = false;
  menu.showPopover();
  positionMenu(menu);
  menu.querySelector(".vDropSearch, .selected, [data-pin], [data-unpin]")?.focus({preventScroll: true});
}
function repositionMenu() {
  const menu = $(".dropmenu:not([hidden])");
  if (menu?.tagButton) closeMenus();
  else if (menu) positionMenu(menu);
}
window.addEventListener("resize", repositionMenu);
document.addEventListener("scroll", event => {
  if (!event.target.closest?.(".dropmenu")) repositionMenu();
}, true);
function closeMenus() {
  document.querySelectorAll(".dropmenu:not([hidden])").forEach(el => {
    el.hidePopover();
    if (el.tagButton) return el.remove();
    el.hidden = true;
    el.previousElementSibling.setAttribute("aria-expanded", "false");
  });
}
function infoButton(text) {
  const hint = esc(t(text));
  return `<button type="button" class="infoButton" aria-label="${hint}" data-info="${hint}">ⓘ</button>`;
}
