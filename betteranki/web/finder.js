// Also runs inside Anki's card webview, with the dashboard's labels and theme.
function showFinder({items, label, empty, search, colors}, done) {
  const dialog = document.createElement("dialog");
  dialog.id = "ba-finder";
  dialog.setAttribute("aria-label", label);
  for (const [name, value] of Object.entries(colors)) dialog.style.setProperty("--" + name, value);
  dialog.innerHTML = `<header>${search}<input role="combobox" aria-controls="ba-matches"
    aria-expanded="true" aria-autocomplete="list" autocomplete="off" spellcheck="false" autofocus>
    <button type="button">Esc</button></header><div id="ba-matches" role="listbox"></div>`;
  const input = dialog.querySelector("input");
  input.placeholder = label;
  input.setAttribute("aria-label", label);
  const list = dialog.lastElementChild;
  const fold = s => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const normalize = s => fold(s).replace(/[\s:›/]+/g, " ").trim();

  function highlight(element, text, words) {
    if (!words.length || !text) {
      element.textContent = text;
      return;
    }
    // Map normalized matches back to the original letters, including combining accents.
    const folded = fold(text);
    const hits = new Uint8Array(folded.length);
    for (const word of words) {
      for (let i = folded.indexOf(word); i >= 0; i = folded.indexOf(word, i + 1))
        hits.fill(1, i, i + word.length);
    }
    let offset = 0, start = 0, marked = false;
    function append(end) {
      const part = text.slice(start, end);
      if (marked) {
        const mark = document.createElement("mark");
        mark.textContent = part;
        element.append(mark);
      } else element.append(part);
      start = end;
    }
    for (const match of text.matchAll(/.\p{M}*/gsu)) {
      const length = fold(match[0]).length;
      const hit = hits.subarray(offset, offset + length).includes(1);
      if (hit !== marked) {
        append(match.index);
        marked = hit;
      }
      offset += length;
    }
    append(text.length);
  }
  const index = items.map(({id, name, kind}) => {
    const parts = name.split("::");
    const title = parts.pop();
    return {id, title, parent: [kind, ...parts].filter(Boolean).join(" › "), key: normalize(title), path: normalize(name)};
  });
  let active;
  function select(row) {
    active?.setAttribute("aria-selected", "false");
    active = row;
    if (!row) return input.removeAttribute("aria-activedescendant");
    row.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({block: "nearest"});
  }
  function draw() {
    const q = normalize(input.value);
    const words = q ? q.split(" ") : [];
    function rank({key, path}) {
      if (key === q || path === q) return 0;
      if (key.startsWith(q)) return 1;
      if (key.includes(" " + q)) return 2;
      if (key.includes(q)) return 3;
      if (words.every(w => key.includes(w))) return 4;
      if (words.every(w => path.includes(w))) return 5;
      return 6;
    }
    const matches = q ? index.map(deck => ({deck, score: rank(deck)}))
      .filter(m => m.score < 6).sort((a,b) => a.score - b.score).map(m => m.deck) : index;
    list.replaceChildren();
    for (const deck of matches.slice(0, 50)) {
      const row = document.createElement("div");
      row.id = "ba-match-" + list.childElementCount;
      row.setAttribute("role", "option");
      row.dataset.id = deck.id;
      row.innerHTML = `<span><strong></strong><small></small></span>
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"
          stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M17 4v8H3m4-4-4 4 4 4"/>
        </svg>`;
      highlight(row.querySelector("strong"), deck.title, words);
      highlight(row.querySelector("small"), deck.parent, words);
      list.append(row);
    }
    select(list.firstElementChild);
    if (!matches.length) list.textContent = empty;
  }
  function finish(id) {
    dialog.close();
    dialog.remove();
    done(id);
  }
  dialog.onclick = e => {
    e.stopPropagation();
    const row = e.target.closest('[role="option"]');
    if (row) finish(row.dataset.id);
    else if (e.target === dialog || e.target.closest("button")) finish();
    else input.focus();
  };
  dialog.oncancel = e => { e.preventDefault(); finish(); };
  dialog.onkeydown = e => {
    e.stopPropagation();
    if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (!["Escape", "Enter", "ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    if (e.key === "Escape") return finish();
    if (!active) return;
    if (e.key === "Enter") return finish(active.dataset.id);
    select(e.key === "ArrowDown" ? active.nextElementSibling || list.firstElementChild
      : active.previousElementSibling || list.lastElementChild);
  };
  input.oninput = draw;
  (document.querySelector("#swiss") || document.body).append(dialog);
  dialog.showModal();
  draw();
}
