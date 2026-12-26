// Embedded footer and companion scene for Overview and finished decks in all themes.
window.baPet = studyPet(false, {suspended});
window.baReviewSettings = next => {
  prefs = next;
  window.baPet.refresh();
};
window.baFinishedFooter = buttons => {
  let footer = document.getElementById("ba-finished-actions");
  if (!footer) {
    footer = document.createElement("footer");
    footer.id = "ba-finished-actions";
    document.body.append(footer);
    const measure = () => footer.isConnected && document.documentElement.style.setProperty(
      "--ba-footer-height", footer.offsetHeight + "px"
    );
    new ResizeObserver(measure).observe(footer);
    measure();
  }
  footer.replaceChildren(...buttons.map(([label, title, disabled], index) => {
    const action = document.createElement("button");
    action.textContent = label;
    action.title = title;
    action.disabled = disabled;
    action.onclick = () => pycmd("better-finished-action:" + index);
    return action;
  }));
  document.documentElement.style.setProperty("--ba-footer-height", footer.offsetHeight + "px");
  window.baPet?.layout();
};
