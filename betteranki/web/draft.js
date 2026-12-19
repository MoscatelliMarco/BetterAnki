(origin, text, images, previous, serial) => {
  if (location.origin !== origin) return false;
  // This state lives in Qt's isolated script world. Stop retries on user input
  // so a late render cannot replace edits or reinsert a sent message.
  if (window.baDraft?.serial !== serial) {
    window.baDraft?.controller.abort();
    const controller = new AbortController();
    const state = window.baDraft = {serial, controller};
    for (const type of ["keydown", "pointerdown", "paste", "drop", "beforeinput"]) {
      document.addEventListener(type, event => {
        if (event.isTrusted && !state.writing) state.edited = true;
      }, {capture: true, signal: controller.signal});
    }
  }
  const state = window.baDraft;
  if (state.edited) return "edited";
  const selectors = [
    "#prompt-textarea", ".ProseMirror[contenteditable=true]", "rich-textarea [contenteditable=true]",
    "[contenteditable=true][role=textbox]", "textarea"
  ];
  const editor = selectors.flatMap(selector => [...document.querySelectorAll(selector)])
    .find(el => (el.isContentEditable || el instanceof HTMLTextAreaElement) &&
      el.getClientRects().length && !el.closest('form[action*=login], [role=search], [aria-hidden=true]') &&
      !el.disabled && !el.readOnly && getComputedStyle(el).visibility === "visible");
  if (!editor) return false;
  const normalize = value => value.replace(/\s+/g, " ").trim();
  const read = () => normalize(editor.value ?? editor.innerText);
  const current = read();
  const expected = normalize(text);
  if (current && current !== expected) {
    const generated = /^(Explain this selection: |Explain this flashcard\. Question: |Explain this\. (Focus on: .+? )?Question: )/.test(current);
    if (!generated && current !== normalize(previous)) return "occupied";
  }
  if (current !== expected) {
    state.writing = true;
    try {
      editor.focus();
      if (editor instanceof HTMLTextAreaElement) editor.select();
      else window.getSelection().selectAllChildren(editor);
      if (!document.execCommand("insertText", false, text) || read() !== expected) return false;
    } finally {
      state.writing = false;
    }
  }
  // An in-place refresh keeps the same images and provider attachment tray.
  if (images.length && !state.attached && !(current && current === normalize(previous))) {
    const data = new DataTransfer();
    images.forEach(([type, encoded], i) => {
      const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
      data.items.add(new File([bytes], 'card-' + (i+1) + '.' + type.split('/')[1], {type}));
    });
    editor.dispatchEvent(new ClipboardEvent("paste", {clipboardData: data, bubbles: true, cancelable: true}));
    state.attached = true;
  }
  return current === expected ? "matched" : "inserted";
}
