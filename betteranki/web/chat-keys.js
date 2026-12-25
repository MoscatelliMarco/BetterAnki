(() => {
  if (location.origin !== "https://chatgpt.com") return;

  // Give the site's key handlers first refusal (including suggestion menus).
  // Narrow layouts can instead let Chromium insert a newline.
  let enter;
  window.addEventListener("keydown", event => {
    enter = null;
    if (!event.isTrusted || event.key !== "Enter" || event.isComposing || event.keyCode === 229 ||
        event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) return;
    const editor = event.target;
    if (!editor.matches?.("#mobile-composer-prompt, #prompt-textarea") ||
        !(editor.isContentEditable || editor instanceof HTMLTextAreaElement)) return;
    enter = event;
  }, true);
  window.addEventListener("keyup", () => { enter = null; }, true);
  window.addEventListener("blur", () => { enter = null; });

  window.addEventListener("beforeinput", event => {
    const key = enter;
    enter = null;
    if (!key || key.defaultPrevented || key.target !== event.target ||
        !event.isTrusted || !event.cancelable || event.defaultPrevented || event.isComposing ||
        !["insertParagraph", "insertLineBreak"].includes(event.inputType)) return;

    const scope = event.target.closest("form, #composer-background") || document;
    const send = [...scope.querySelectorAll('button[data-testid="send-button"], button#composer-submit-button[type="submit"]:not([data-testid])')]
      .find(button => button.getClientRects().length && getComputedStyle(button).visibility === "visible" &&
        !button.matches(':disabled, [aria-disabled="true"]'));
    if (!send) return;
    event.preventDefault();
    if (!key.repeat) send.click();
  });
})();
