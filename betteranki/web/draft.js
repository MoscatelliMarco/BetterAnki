(origin, text, images, previous, serial, recheck) => {
  if (location.origin !== origin) return false;
  if (recheck && window.baDraft?.serial !== serial) return "edited";
  // This state lives in Qt's isolated script world. Stop retries on user input
  // so a late render cannot replace edits or reinsert a sent message.
  if (window.baDraft?.serial !== serial) {
    const {userDraft, attached = 0} = window.baDraft ?? {};
    window.baDraft?.controller.abort();
    const controller = new AbortController();
    const state = window.baDraft = {serial, controller, userDraft, attached};
    for (const type of ["keydown", "pointerdown", "paste", "drop", "beforeinput", "input"]) {
      document.addEventListener(type, event => {
        if (!event.isTrusted || state.writing) return;
        if (type === "input" && (event.target instanceof HTMLTextAreaElement || event.target.isContentEditable))
          state.userDraft = event.target.value ?? event.target.innerText;
        if (type === "input" && !state.userDraft) state.attached = 0;
        if (type !== "pointerdown" || event.target.closest("button,[role=button]")) state.edited = true;
      }, {capture: true, signal: controller.signal});
    }
  }
  const state = window.baDraft;
  if (state.edited) return "edited";
  const selectors = [
    "#mobile-composer-prompt", "#prompt-textarea", "textarea.message-input-textarea",
    ".ProseMirror[contenteditable=true]", "rich-textarea [contenteditable=true]",
    "[contenteditable=true][role=textbox]", "[data-lexical-editor=true]", "textarea"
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
    if (current === normalize(state.userDraft ?? "")) return "occupied";
    const generated = /^Explain what the question is asking (?:without giving away the answer|and why the answer is correct)\. (?:Focus on the selected text and explain how it fits\. \*\*Selected text:\*\* .*? )?\*\*Question:\*\*/.test(current) ||
      /^(Explain this selection: |Explain this flashcard\. Question: |Explain this\. (Focus on: .+? )?Question: )/.test(current);
    if (!generated && current !== normalize(previous)) return "occupied";
  }
  if (current !== expected) {
    state.writing = true;
    try {
      editor.focus();
      if (editor instanceof HTMLTextAreaElement) editor.select();
      else window.getSelection().selectAllChildren(editor);
      document.execCommand("insertText", false, text);
      if (read() !== expected && editor instanceof HTMLTextAreaElement) {
        // Use the prototype setter so controlled inputs see a change on input.
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(editor, text);
        editor.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertReplacementText", data: text}));
      }
      if (!editor.isConnected || read() !== expected) return false;
    } finally {
      state.writing = false;
    }
  }
  // The tray belongs to this document. A restored draft on a different
  // document does not imply that the provider also restored its files.
  if (images.length) {
    if (!current && !state.written) state.attached = 0;
    state.written = true;
    const pending = images.slice(state.attached);
    if (pending.length) {
      const transfer = new DataTransfer();
      pending.forEach(([type, encoded], i) => {
        const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
        const name = "image-" + (state.attached + i + 1) + "." + type.split("/")[1];
        transfer.items.add(new File([bytes], name, {type}));
      });
      // Prefer paste where the composer handles clipboard images. Else
      // choose an upload control that accepts the entire batch.
      const upload = {
        "chatgpt.com": "paste", "claude.ai": "paste",
        "gemini.google.com": "image", "copilot.com": "image", "muse.ai": "image",
        "grok.com": "file", "chat.deepseek.com": "file", "chat.qwen.ai": "file"
      }[location.hostname];
      const accepts = input => {
        const types = input.accept.toLowerCase().split(",").map(t => t.trim());
        return !input.disabled && !input.webkitdirectory && !input.hasAttribute("capture") &&
          (input.multiple || pending.length === 1) && pending.every(([type]) =>
            types.some(t => t === "image/*" || t === type || t === "." + type.split("/")[1] ||
              (type === "image/jpeg" && t === ".jpg") || (upload === "file" && (!t || t === "*/*"))));
      };
      const scope = editor.closest("form") || document;
      const inputs = [...scope.querySelectorAll('input[type="file"]')].filter(accepts);
      const preferred = {
        "chatgpt.com": "octane-mobile-composer-photos-input",
        "chat.qwen.ai": "filesUpload"
      }[location.hostname];
      const picker = preferred && document.getElementById(preferred);
      const direct = picker instanceof HTMLInputElement && picker.type === "file" && accepts(picker);
      const input = direct ? picker : inputs.find(el => el.accept.startsWith("image/")) ||
        (inputs.length === 1 && inputs[0]);
      const paste = () => editor.dispatchEvent(new ClipboardEvent("paste", {
        clipboardData: transfer, bubbles: true, cancelable: true, composed: true
      }));
      const tryPaste = !input || (upload === "paste" && !direct);
      // A canceled paste means the site handled it. Don't also fire change.
      const handled = tryPaste && !paste();
      if (!handled && input) {
        input.files = transfer.files;
        input.dispatchEvent(new Event("input", {bubbles: true}));
        input.dispatchEvent(new Event("change", {bubbles: true}));
      }
      state.attached = images.length;
    }
  }
  return current === expected ? "matched" : "inserted";
}
