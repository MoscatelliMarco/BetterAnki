// Parse in a detached template. Never mount note HTML, event handlers,
// external stylesheets or URLs inside the privileged Anki WebView.
const previewTags = new Set(
  "b strong i em s strike del sub sup u mark br hr p div span blockquote pre code kbd ul ol li table thead tbody tr th td h1 h2 h3 h4 h5 h6".split(
    " "
  )
);
function previewTree(html) {
  const template = document.createElement("template");
  template.innerHTML = html;
  function copy(parent, target) {
    for (const node of parent.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) {
        target.append(node.data);
        continue;
      }
      if (node.nodeType !== Node.ELEMENT_NODE || node.namespaceURI !== "http://www.w3.org/1999/xhtml")
        continue;
      const tag = node.localName;
      if (["script", "style", "link", "object", "iframe", "embed", "template", "noscript"].includes(tag))
        continue;
      if (tag === "img") {
        const src = node.getAttribute("src") || "";
        if (/^[^/\\:?#%]+\.(?:png|jpe?g|gif|webp|avif|bmp)$/i.test(src)) {
          const img = document.createElement("img");
          img.alt = node.getAttribute("alt") || src;
          img.loading = "lazy";
          img.src = encodeURIComponent(src);
          target.append(img);
        }
        continue;
      }
      if (!previewTags.has(tag)) {
        copy(node, target);
        continue;
      }
      const el = document.createElement(tag);
      if (tag === "span" && node.classList.contains("ba-tex")) {
        el.className = "formula";
        el.textContent = node.textContent;
      } else {
        if (tag === "span") {
          for (const name of node.classList) if (/^hljs-[\w-]+$/.test(name)) el.classList.add(name);
        }
        for (const prop of [
          "font-style",
          "font-weight",
          "text-decoration-line",
          "text-align",
          "vertical-align",
          "color",
          "background-color"
        ]) {
          const value = node.style?.getPropertyValue(prop);
          if (value) el.style.setProperty(prop, value);
        }
        copy(node, el);
      }
      target.append(el);
    }
  }
  const fragment = document.createDocumentFragment();
  copy(template.content, fragment);
  return fragment;
}

// Convert one expression at a time so switching pages can retire old jobs.
// MathJax output is never part of a field sent to the collection.
let typesetting = Promise.resolve();
function showPreview(el, html, fallback = "") {
  el.replaceChildren(previewTree(html));
  if (!el.textContent.trim() && !el.querySelector("img")) el.textContent = fallback;
  for (const node of el.querySelectorAll(".formula")) {
    const tex = node.textContent;
    typesetting = typesetting
      .then(async () => {
        if (!node.isConnected) return;
        const mj = window.MathJax;
        await mj.startup.promise;
        if (!node.isConnected) return;
        const xml = await mj.tex2mmlPromise(tex, { display: false });
        const parsed = new DOMParser().parseFromString(xml, "application/xml").documentElement;
        if (parsed.localName !== "math" || parsed.querySelector("merror")) return;
        // Recreate presentation MathML only. Card content cannot supply links or handlers.
        function copyMath(n) {
          if (n.nodeType === Node.TEXT_NODE) return document.createTextNode(n.data);
          if (n.namespaceURI !== "http://www.w3.org/1998/Math/MathML" || !/^m[a-z]+$/.test(n.localName))
            return document.createTextNode("");
          const m = document.createElementNS(n.namespaceURI, n.localName);
          for (const attr of [
            "mathvariant",
            "stretchy",
            "fence",
            "separator",
            "accent",
            "linethickness",
            "columnalign",
            "rowspan",
            "columnspan",
            "width",
            "height",
            "depth"
          ])
            if (n.hasAttribute(attr)) m.setAttribute(attr, n.getAttribute(attr));
          for (const child of n.childNodes) m.append(copyMath(child));
          return m;
        }
        node.replaceChildren(copyMath(parsed));
      })
      .catch(() => {
        /* Invalid TeX stays readable as text. */
      });
  }
}
function simpleField(value) {
  const doc = document.createElement("template");
  doc.innerHTML = value;
  return [...doc.content.querySelectorAll("*")].every(
    e => /^(B|STRONG|EM|I|U|SUP|SUB|BR|DIV|P|UL|OL|LI|S|STRIKE)$/.test(e.tagName) && !e.attributes.length
  );
}
function formatTools(hidden) {
  const tools = [
    ["bold", "<b>B</b>"],
    ["italic", "<i>I</i>"],
    ["underline", "<u>U</u>"],
    ["superscript", "x²"],
    ["subscript", "x₂"],
    ["strikeThrough", "<s>S</s>"],
    ["insertUnorderedList", ic("list")],
    ["insertOrderedList", ic("ordered")],
    ["removeFormat", t("Clear")]
  ];
  return `<div class="format" ${hidden ? "hidden" : ""}>${tools
    .map(
      ([a, l]) =>
        `<button data-format="${a}" aria-label="${t(
          { insertOrderedList: "Numbered list", insertUnorderedList: "List", strikeThrough: "Strikethrough", removeFormat: "Clear" }[a] || a
        )}">${l}</button>`
    )
    .join("")}</div>`;
}
function fieldHTML(value, i, label) {
  const simple = simpleField(value);
  const formatted =
    (!!edit.id && !!value) ||
    !simple ||
    /\\[([]|\$[^$]+\$|\$\$|\*\*|__|`|^#{1,6} |^[-*] |\[[^\]]+\]\(/m.test(value);
  const raw = !simple;
  return `<div class="fieldHeading"><label id="label${i}">${esc(label)}</label><button class="viewMode" type="button" data-mode="${i}">${t(
    formatted ? (raw ? "Edit source" : "Edit") : "Preview"
  )}</button></div>
    ${raw ? "" : formatTools(formatted)}
    <div class="fieldPreview rich" aria-labelledby="label${i}" ${formatted ? "" : "hidden"}></div>
    ${
      raw
        ? `<textarea spellcheck="false" aria-labelledby="label${i}" data-field="${i}" hidden>${esc(
            value
          )}</textarea>`
        : `<div role="textbox" aria-labelledby="label${i}" data-field="${i}" contenteditable="true" ${
            formatted ? "hidden" : ""
          }></div>`
    }`;
}
function initFields() {
  document.querySelectorAll(".editor [data-field]").forEach(el => {
    const i = +el.dataset.field;
    if (el.isContentEditable || el.hasAttribute("contenteditable"))
      el.replaceChildren(previewTree(edit.fields[i]));
    if (el.hidden) fieldPreview(el);
  });
}
async function fieldPreview(el) {
  const i = +el.dataset.field,
    value = edit.fields[i];
  const html = edit.previews?.[i] ?? (await rpc("preview", { value }));
  if (!el.isConnected || !el.hidden || edit?.fields[i] !== value) return;
  showPreview(el.previousElementSibling, html);
}
function switchField(btn) {
  const field = btn.closest(".field"),
    box = field.querySelector(".fieldPreview"),
    el = box.nextElementSibling;
  box.hidden = !box.hidden;
  el.hidden = !box.hidden;
  const bar = field.querySelector(".format");
  if (bar) bar.hidden = el.hidden;
  btn.textContent = t(el.hidden ? (el.tagName === "TEXTAREA" ? "Edit source" : "Edit") : "Preview");
  if (el.hidden) fieldPreview(el);
  else el.focus();
}
