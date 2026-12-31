// Desktop only. The profile returns key presence, never the stored secret.
let voiceTab = "Models",
  voiceLog = [],
  voiceProblem = null;
const voiceLists = new Map();
const voiceLoading = new Map();
const voiceModelErrors = new Map();
const editingFields = new Set();
const expandedVoice = new Set();
const expandedVoiceCodes = new Set();
const expandedVoiceSessions = new Set();
const voiceRPC = (op, params = {}) => rpc("voice", { op, ...params });
const voiceHint = s => `<small>${esc(s)}</small>`;
function voiceConfirm(message, actionLabel = "Delete") {
  return new Promise(resolve => {
    const dialog = document.createElement("dialog");
    dialog.className = "vConfirm";
    dialog.setAttribute("aria-modal", "true");
    dialog.innerHTML = `<p>${esc(t(message))}</p><div class="vConfirmActions">
      <button type="button" class="vBtn" data-confirm="0">${t("Cancel")}</button>
      <button type="button" class="vConfirmDanger" data-confirm="1">${esc(t(actionLabel))}</button>
    </div>`;
    let done = false;
    const finish = ok => {
      if (done) return;
      done = true;
      dialog.close();
      dialog.remove();
      resolve(ok);
    };
    dialog.addEventListener("click", ev => {
      const btn = ev.target.closest("[data-confirm]");
      if (btn) finish(btn.dataset.confirm === "1");
      else if (ev.target === dialog) finish(false);
    });
    dialog.addEventListener("cancel", ev => {
      ev.preventDefault();
      ev.stopPropagation();
      finish(false);
    });
    dialog.addEventListener("keydown", ev => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        finish(false);
      }
    });
    ($("#preferences") || document.body).append(dialog);
    dialog.showModal();
    dialog.querySelector('[data-confirm="0"]')?.focus();
  });
}
function voiceSetProblem(target, message) {
  voiceProblem = message ? { target, message } : null;
}
function voiceNotice(message) {
  const match = /^Add an API key for (.+)\.$/.exec(message);
  return match ? t("Add an API key for {name}.").replace("{name}", match[1]) : t(message);
}
function voiceErr(target) {
  if (!voiceProblem || voiceProblem.target !== target) return "";
  return `<div role="alert" class="vFieldError">${esc(voiceNotice(voiceProblem.message))}</div>`;
}
function voiceProgressPct(text) {
  const m = String(text || "").match(/(\d{1,3})%/);
  return m ? Math.min(100, Math.max(0, Number(m[1]))) : null;
}
function voiceProgressText(text) {
  return String(text || "").replace(/^[^·]+?(?= · |$)/, label => t(label));
}
function voiceProgressLabel(text) {
  return esc(voiceProgressText(text)).replace(/(\d{1,3}%)$/, '<span class="vProgressPct">$1</span>');
}
function updateVoiceProgress(downloads) {
  if (!prefs.voice) return;
  prefs.voice.downloads = downloads;
  for (const [id, { text }] of Object.entries(downloads)) {
    const card = $(`.vModel[data-model="${CSS.escape(id)}"]`);
    if (!card) continue;
    const box = card.querySelector(".vModelProgress");
    if (!box) {
      updateVoiceInstall({ id, voice: prefs.voice });
      continue;
    }
    const label = box.querySelector(".vProgressText");
    if (label.textContent === voiceProgressText(text)) continue;
    label.innerHTML = voiceProgressLabel(text);
    const fill = box.querySelector(".vProgressFill");
    const pct = voiceProgressPct(text);
    fill.classList.toggle("indeterminate", pct === null);
    fill.style.width = pct === null ? "" : pct + "%";
  }
}
function updateVoiceInstall({ id, voice }) {
  prefs.voice = voice;
  if (category !== "Voice" || voiceTab !== "Models" || !$("#preferences")?.open) return;
  const card = $(`.vModel[data-model="${CSS.escape(id)}"]`);
  if (!card) return;
  const focused = card.contains(document.activeElement);
  card.outerHTML = voiceCatalog(voice.catalog[id].kind, id);
  if (focused) $(`.vModel[data-model="${CSS.escape(id)}"] .vBtn:enabled`)?.focus({ preventScroll: true });
}
function voiceLabel(title, tip = "", htmlFor = "") {
  const text = htmlFor
    ? `<label for="${esc(htmlFor)}">${esc(t(title))}</label>`
    : `<span>${esc(t(title))}</span>`;
  return `<span class="vLabelText">${text}${tip ? " " + infoButton(tip) : ""}</span>`;
}
function voiceSwitch(key, title, checked, tip = "") {
  const id = "v-" + key;
  return `<div class="prefToggle">${voiceLabel(title, tip, id)}
    <input id="${esc(id)}" type="checkbox" role="switch" data-voice="${esc(key)}" ${checked ? "checked" : ""}></div>${voiceErr(key)}`;
}
function voiceProviderDropdown(key, title, selected, choices, tip) {
  const currentLabel = choices.includes(selected) ? selected : choices[0] || "None";
  return `<div class="vLine">${voiceLabel(title, tip)}
    <div class="dropdown vDrop">
      <button type="button" class="range vProvider" data-drop="voice:${esc(key)}" aria-expanded="false"><span>${esc(t(currentLabel))}</span>${ic("right")}</button>
      <div class="dropmenu" popover="manual" hidden>${choices
        .map(value => {
          return `<button type="button" data-vchoice="${esc(key)}" data-value="${esc(value)}" class="${
            value === selected ? "selected" : ""
          }">${esc(t(value))}</button>`;
        })
        .join("")}</div>
    </div>
  </div>${voiceErr(key)}`;
}
function voiceField(key, title, value, hint = "", tip = "", savedKey = false) {
  const id = "v-" + key;
  const secret = key.endsWith("/key");
  const locked = (secret ? savedKey : !!value) && !editingFields.has(key);
  const action = t(locked ? "Edit" : "Save") + " " + t(title);
  const error = secret ? voiceKeyError(key.slice(0, key.lastIndexOf("/"))) : voiceErr(key);
  return `<div class="vLine">${voiceLabel(title, tip, id)}<div class="vField">
    <input id="${esc(id)}" type="${secret ? "password" : "text"}" autocomplete="off" spellcheck="false"
      value="${secret && locked ? "••••••••••••" : esc(value)}" placeholder="${esc(t(hint))}"
      maxlength="${secret ? 4096 : 150}" data-vfield="${esc(key)}" ${locked ? "disabled" : ""}>
    <button type="button" class="vFieldAction" data-v${locked ? "edit" : "save"}="${esc(key)}"
      aria-label="${esc(action)}" data-info="${esc(action)}">${ic(locked ? "pencil" : "check")}</button></div></div>${error}`;
}
function voiceChoiceGroup(key, title, selected, choices, tip = "") {
  return `<div class="petChoice vChoiceRow">${voiceLabel(title, tip)}
    <div class="choices" role="group" aria-label="${esc(t(title))}">${choices
      .map(([value, name]) => {
        const active = String(value) === String(selected);
        return `<button type="button" data-vopt="${esc(key)}" data-value="${esc(value)}" aria-pressed="${active}">${esc(t(name))}</button>`;
      })
      .join("")}</div></div>${voiceErr(key)}`;
}
function voiceCatalog(kind, onlyId) {
  const v = prefs.voice,
    current = v.profiles[kind + "/Local"]?.model;
  const names = new Intl.DisplayNames([prefs.lang || "en"], { type: "language" });
  const cards = Object.entries(v.catalog)
    .filter(([id, m]) => m.kind === kind && (!onlyId || onlyId === id))
    .sort(([, a], [, b]) => a.size - b.size)
    .map(([id, m]) => {
      const codes = m.codes ? m.codes.split(" ").filter(Boolean) : [];
      const chip = code => {
        const label = names.of(code.toLowerCase());
        return `<span tabindex="0" data-info="${esc(label)}" aria-label="${esc(label)}">${esc(code)}</span>`;
      };
      const open = expandedVoiceCodes.has(id);
      const shown = open ? codes : codes.slice(0, 6);
      const size = m.builtin
        ? t("Built-in")
        : (m.approximate ? "~" : "") + (m.size / 1e9).toLocaleString(locale(), {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " GB";
      const active = current === id && m.ready;
      const job = v.downloads[id];
      const pct = voiceProgressPct(job?.text);
      const actions = job
        ? `<div class="vModelActions"><button type="button" class="vBtn vStopBtn" data-vstop="${esc(id)}"
            aria-label="${t("Stop")} · ${esc(m.name)}" ${job.stopping ? "disabled" : ""}>${t("Stop")}</button></div>`
        : m.ready
        ? `<div class="vModelActions">${
            m.builtin
              ? ""
              : `<button type="button" class="vRemoveBtn" data-vdelete-model="${esc(id)}" data-name="${esc(
                  m.name
                )}" aria-label="${t("Remove")} · ${esc(m.name)}">${t("Remove")}</button>`
          }<button type="button" class="vBtn" data-vpick="${kind}/Local/model" data-id="${esc(
            id
          )}" aria-pressed="${active}">${
            active ? `<span class="vSelected"><span>✓</span><span>${t("Selected")}</span></span>` : t("Use model")
          }</button></div>`
        : `<div class="vModelActions"><button type="button" class="vBtn" data-vinstall="${esc(id)}">${t("Download")}</button></div>`;
      const progress = job
        ? `<div class="vModelProgress" role="status" aria-label="${esc(m.name)}"><div class="vProgressBar"><div class="vProgressFill${
            pct === null ? " indeterminate" : ""
          }"${pct === null ? "" : ` style="width:${pct}%"`}></div></div><span class="vProgressText">${voiceProgressLabel(
            job.text
          )}</span></div>`
        : "";
      const tail =
        codes.length > 6
          ? `<button type="button" class="vCodesMore" data-vcodes="${esc(id)}" aria-expanded="${open}" aria-label="${
              open ? t("Show fewer languages") : t("Show more languages") + " · " + fmt(codes.length - 6)
            }">${open ? "−" : "+" + (codes.length - 6)}</button>`
          : "";
      return `<div class="vModel" data-model="${esc(id)}">
      <img class="vModelLogo" width="24" height="24" alt="${esc(m.maker)}" data-info="${esc(m.maker)}"
        src="${prefs.providerIcons[m.maker === "OpenAI" ? "ChatGPT" : m.maker]}">
      <div class="vModelMain">
        <div class="vModelTitle"><b>${esc(m.name)}</b><span class="vModelSize">${esc(size)}</span></div>
        <div class="vModelDesc">${esc(t(m.description))}</div>
        ${
          codes.length
            ? `<div class="vCodes">${shown.slice(0, -1).map(chip).join("")}${
                tail ? `<div class="vCodesTail">${chip(shown.at(-1))}${tail}</div>` : chip(shown.at(-1))
              }</div>`
            : ""
        }
      </div>
      ${actions}
      ${progress}
      ${v.downloadErrors[id] ? `<div role="alert" class="vFieldError">${esc(voiceNotice(v.downloadErrors[id]))}</div>` : voiceErr("model:" + id)}
      </div>`;
    })
    .join("");
  if (onlyId) return cards;
  const reveal = `<div class="vRevealRow"><button type="button" class="vRevealBtn" data-vreveal><span>${esc(
    t(v.revealLabel || "Reveal in Finder")
  )}</span>${ic("up")}</button></div>`;
  return cards + reveal;
}
function voiceCanAutoFetch(provider, p) {
  if (provider === "Local") return false;
  if (provider === "Ollama") return true;
  if (provider === "Custom") return !!p.url;
  return !!p.saved;
}
function voiceIsAuthError(message) {
  return /denied access|unauthorized|invalid.*key|api key/i.test(String(message || ""));
}
function voiceModelChoicesHtml(key, selected, models, query) {
  const q = String(query || "").trim().toLowerCase();
  const shown = q ? models.filter(m => m.toLowerCase().includes(q)) : models;
  if (!shown.length) return `<div class="vDropEmpty">${t("No matching models.")}</div>`;
  return shown
    .map(
      name =>
        `<button type="button" data-vchoice="${esc(key)}" data-value="${esc(name)}" class="${
          name === selected ? "selected" : ""
        }">${esc(name)}</button>`
    )
    .join("");
}
// Update the picker in isolation so a late reply cannot erase a key or URL being typed.
function updateVoicePicker(kind, group) {
  const button = document.querySelector(`[data-vrefresh-group="${CSS.escape(group)}"]`);
  if (!button) return;
  const provider = prefs.voice.options[kind];
  if (group !== kind + "/" + provider) return;
  const row = button.closest(".vLine");
  const keyRow = document.getElementById("v-" + group + "/key").closest(".vLine");
  for (const field of [row, keyRow]) {
    if (field.nextElementSibling?.matches(".vFieldError")) field.nextElementSibling.remove();
  }
  keyRow.insertAdjacentHTML("afterend", voiceKeyError(group));
  const html = voiceModelPicker(kind, provider, group, prefs.voice.profiles[group] || {});
  const replacement = document.createElement("template");
  replacement.innerHTML = html;
  // Keep the same SVG mounted until its current rotation finishes.
  const next = replacement.content.querySelector(".vRefreshBtn");
  button.disabled = next.disabled;
  if (voiceLoading.has(group)) button.classList.add("spinning");
  row.querySelector(".vDrop").replaceWith(replacement.content.querySelector(".vDrop"));
  const error = replacement.content.querySelector(".vFieldError");
  if (error) row.after(error);
  if (kind === "controller") {
    row.closest(".vGroup").querySelector(".vThinking").outerHTML = voiceThinking(group);
  }
}
async function loadVoiceModels(kind, group, { force = false } = {}) {
  if (group !== kind + "/" + prefs.voice.options[kind] || voiceLoading.has(group)) return;
  if (!force && (voiceLists.has(group) || voiceModelErrors.has(group))) return;
  const request = Symbol();
  voiceLoading.set(group, request);
  voiceModelErrors.delete(group);
  if (voiceProblem?.target === group + "/model") voiceProblem = null;
  updateVoicePicker(kind, group);
  try {
    const result = await voiceRPC("models", { kind });
    if (voiceLoading.get(group) !== request) return;
    const models = kind === "controller" ? result.models : result;
    if (group !== kind + "/" + prefs.voice.options[kind]) return;
    if (kind === "controller") prefs.voice.thinking = result.thinking;
    voiceLists.set(group, models);
    if (!models.length) voiceModelErrors.set(group, { message: t("No models available") + "." });
  } catch (error) {
    if (voiceLoading.get(group) !== request) return;
    const message = error.message || t("Could not load models.");
    voiceLists.delete(group);
    voiceModelErrors.set(group, { message, authError: voiceIsAuthError(message) });
  } finally {
    if (voiceLoading.get(group) === request) {
      voiceLoading.delete(group);
      updateVoicePicker(kind, group);
    }
  }
}
function voiceKeyError(group) {
  const error = voiceModelErrors.get(group);
  return voiceErr(group + "/key") ||
    (error?.authError ? `<div role="alert" class="vFieldError">${esc(error.message)}</div>` : "");
}
function voiceModelPicker(kind, provider, group, p) {
  const key = group + "/model";
  const canFetch = voiceCanAutoFetch(provider, p);
  const loading = voiceLoading.has(group);
  const errObj = voiceModelErrors.get(group);
  const models = voiceLists.get(group) || [];
  const unavailable = p.model && models.length && !models.includes(p.model);
  const cannotSelect = !!errObj;
  const disabled = loading || !canFetch || cannotSelect || !models.length;
  const label = loading
    ? "Loading models…"
    : cannotSelect
    ? "Cannot select a model"
    : p.model && models.includes(p.model)
    ? p.model
    : models.length
    ? "Choose a model"
    : provider === "Custom" && !p.url
    ? "Enter a Base URL first"
    : !canFetch
    ? "Add an API key first"
    : "No models available";
  const modelErrorHtml =
    voiceProblem?.target === key
      ? voiceErr(key)
      : errObj
      ? `<div role="alert" class="vFieldError">${esc(
          errObj.authError ? t("API key is invalid or lacks model access.") : errObj.message
        )}</div>`
      : unavailable && !loading
      ? `<div role="alert" class="vFieldError">${esc(p.model)} · ${t("Unavailable")}. ${t("Choose a model")}.</div>`
      : "";
  const refreshBtn = `<button type="button" class="vRefreshBtn${loading ? " spinning" : ""}" data-vrefresh="${esc(
        kind
      )}" data-vrefresh-group="${esc(group)}" aria-label="${t("Refresh models")}" data-info="${t("Refresh models")}" ${
        loading || !canFetch ? "disabled" : ""
      }>${ic("refresh")}</button>`;
  return `<div class="vLine">${voiceLabel("Model")}
    <div class="vModelPickRow">
      <div class="dropdown vDrop">
        <button type="button" class="range vDropBtn" data-drop="voice:${esc(key)}" aria-expanded="false" ${
          disabled ? "disabled" : ""
        }><span>${esc(label === p.model ? label : t(label))}</span>${ic("down")}</button>
        <div class="dropmenu vModelMenu" popover="manual" hidden>
          <input type="search" class="vDropSearch" placeholder="${t("Search models")}…" autocomplete="off" spellcheck="false" data-vmodel-search="${esc(
            group
          )}" data-vmodel-key="${esc(key)}" data-vmodel-selected="${esc(p.model || "")}" aria-label="${t("Search models")}">
          <div class="vDropList">${voiceModelChoicesHtml(key, p.model || "", models, "")}</div>
        </div>
      </div>
      ${refreshBtn}
    </div>
  </div>${modelErrorHtml}`;
}
function voiceThinking(group) {
  const key = group + "/thinking";
  const local = group === "controller/Local";
  const model = prefs.voice.profiles[group]?.model;
  const { options, value } = prefs.voice.thinking;
  const ready = model && (local ? prefs.voice.catalog[model]?.ready :
    !voiceLoading.has(group) && voiceLists.get(group)?.includes(model));
  const choices = ready && options.length ? (local ? options : ["", ...options]) : [];
  const label = v => {
    if (!v) return "Model default";
    if (v === "none") return "Off";
    if (v === "enabled") return "On";
    if (v === "xhigh") return "Extra high";
    if (/^\d+$/.test(v)) return fmt(Number(v)) + " tokens";
    return v[0].toUpperCase() + v.slice(1);
  };
  return `<div class="vLine vThinking">${voiceLabel("Thinking budget")}
    <div class="dropdown vDrop">
      <button type="button" class="range vDropBtn" data-drop="voice:${esc(key)}" aria-label="${t("Thinking budget")}"
        aria-expanded="false" ${choices.length ? "" : "disabled"}>
        <span>${choices.length ? esc(t(label(value))) : t("Unavailable")}</span>${ic("down")}</button>
      <div class="dropmenu" popover="manual" hidden>${choices.map(v =>
        `<button type="button" data-vchoice="${esc(key)}" data-value="${esc(v)}"
          class="${v === value ? "selected" : ""}">${esc(t(label(v)))}</button>`
      ).join("")}</div>
    </div>
  </div>${voiceErr(key)}`;
}
function voiceProvider(kind) {
  const v = prefs.voice,
    provider = v.options[kind],
    group = kind + "/" + provider;
  const p = v.profiles[group] || {},
    local = provider === "Local",
    ollama = provider === "Ollama",
    custom = provider === "Custom";
  const label = kind === "controller" ? "Controller" : "Transcription";
  const tip =
    kind === "speech"
      ? "Only this transcriber receives voice audio while the assistant is open."
      : "";
  let body = "";
  if (local) body = voiceCatalog(kind);
  else {
    if (custom || ollama)
      body += voiceField(
        group + "/url",
        "Base URL",
        p.url || (ollama ? "http://127.0.0.1:11434/api" : ""),
        "https://example.org/v1",
        ollama
          ? "Use an Ollama API base ending in /api."
          : "Use an OpenAI-compatible base URL. Changing it clears the saved key."
      );
    body += voiceField(
      group + "/key",
      "API key",
      "",
      ollama || custom ? "Optional" : "Enter key",
      "Keys are stored in plain text in this Anki profile.",
      !!p.saved
    );
    body += voiceModelPicker(kind, provider, group, p);
    if (
      voiceCanAutoFetch(provider, p) &&
      !voiceLists.has(group) &&
      !voiceLoading.has(group) &&
      !voiceModelErrors.has(group)
    ) {
      queueMicrotask(() => {
        if (category === "Voice" && voiceTab === "Models" && $("#preferences")?.open) {
          loadVoiceModels(kind, group);
        }
      });
    }
  }
  if (kind === "controller") body += voiceThinking(group);
  return `<section class="vGroup">${voiceProviderDropdown(kind, label, provider, v.providers[kind], tip)}${body}</section>`;
}
async function refreshVoiceHistory() {
  const visible = () => category === "Voice" && voiceTab === "History" && $("#preferences")?.open;
  if (!visible()) return;
  const rows = await voiceRPC("history");
  if (!visible()) return;
  const opened = [...document.querySelectorAll(".vEvent details[open]")].map(el => el.dataset.event);
  voiceLog = rows.concat(voiceLog.filter(item => item.id < rows.at(-1)?.id));
  drawSettings();
  for (const id of opened) document.querySelector(`.vEvent [data-event="${id}"]`)?.setAttribute("open", "");
}
function voiceHistory() {
  if (!voiceLog.length)
    return `<div class="vEmpty"><b>${t("No conversations yet")}</b><small>${t("Your voice requests and tool activity will appear here.")}</small></div>`;
  const sessions = new Map();
  for (const item of voiceLog) {
    if (!sessions.has(item.session)) sessions.set(item.session, []);
    sessions.get(item.session).push(item);
  }
  // Keep the newest session first, with each request above its result.
  return (
    `<div class="vLine"><small>${t("Saved on this device")}</small><button type="button" class="vBtn" data-vdelete="">${t("Clear history")}</button></div>${voiceErr(
      "history"
    )}` +
    Array.from(sessions.entries())
      .map(([sessionId, rawRows]) => {
        const rows = [...rawRows].reverse();
        const open = expandedVoiceSessions.has(sessionId);
        const shown = open ? rows : rows.slice(0, 3);
        const firstDate = new Date(rows[0].time * 1000);
        const firstTiming = firstDate.toLocaleTimeString(locale(), { hour12: false });
        const header = `<div class="vLine vSession"><strong>${firstDate.toLocaleDateString(locale())} · ${firstTiming}</strong><button type="button" class="vIconBtn vTrashBtn" data-vdelete="${esc(
          sessionId
        )}" aria-label="${t("Delete session")}" data-info="${t("Delete session")}">${ic("trash")}</button></div>`;
        const items = shown
          .map(item => {
            const date = new Date(item.time * 1000);
            const duration = item.end ? " · " + (item.end - item.time).toLocaleString(locale(), {style: "unit", unit: "second", minimumFractionDigits: 2, maximumFractionDigits: 2}) : "";
            const timing = date.toLocaleTimeString(locale(), { hour12: false });
            const formatArg = v => (typeof v === "string" ? v : JSON.stringify(v));
            const params = Object.entries(item.parameters || {});
            const args = params
              .map(([k, v]) => `<div class="vParam">${esc(k)}: ${esc(formatArg(v))}</div>`)
              .join("");
            const failed = item.status === "failed";
            const undone = item.status === "undone";
            const canUndoFlag = item.tool === "set_flag" && item.canUndo && item.status === "done";
            const options = Array.isArray(item.options) && item.options.length
              ? `<span class="vMeta">${t("Options")}</span>${item.options.map(opt => `<div class="vParam">${esc(opt)}</div>`).join("")}`
              : "";
            const thinkingSteps = Array.isArray(item.steps) && item.steps.length
              ? `<span class="vMeta">${t("Trace")}</span>${item.steps.map(step => `<div class="vParam">· ${esc(step)}</div>`).join("")}`
              : "";
            const thinkingTitle = item.cancelled ? "Thinking cancelled" : item.end ? "Thought" : "Thinking…";
            const thinkingStatus = item.cancelled ? "cancelled" : item.end ? "done" : "running";
            const thinkingBody =
              (item.model ? `<span class="vMeta">${t("Model")}</span><div class="vParam">${esc(item.model)}</div>` : "") +
              thinkingSteps +
              `<span class="vMeta">${t("Thinking")}</span>${
                item.thinking_text
                  ? `<div class="vParam">${esc(item.thinking_text)}</div>`
                  : `<small>${t(item.end || item.cancelled ? "No reasoning text returned by this model." : "Waiting for reasoning…")}</small>`
              }` +
              (item.result ? `<span class="vMeta">${t("Result")}</span><div class="vParam">${esc(item.result)}</div>` : "");
            const toolDetails = `<details data-event="${item.id}"${failed ? ' class="vFailed"' : ""}><summary>
                    <span class="vStepIcon">${ic(failed ? "close" : undone ? "back" : item.status === "done" ? "check" : "clock")}</span>
                    <span>${esc(item.label)}</span><small>${esc(t(item.status))}${duration}</small>${ic("right")}
                  </summary><div class="vArgs"><span class="vMeta">${t("Parameters")}</span>${
                    args || `<small>${t("No parameters")}</small>`
                  }${options}<small${failed ? ' class="vError"' : ""}>${failed ? t("Error") + " · " : ""}${esc(
                    item.detail || t("No details")
                  )}${
                    item.end
                      ? " · " + t("Finished") + " " + new Date(item.end * 1000).toLocaleTimeString(locale(), { hour12: false })
                      : ""
                  }</small></div></details>`;
            const result =
              item.kind === "tool"
                ? canUndoFlag
                  ? `<div class="vToolRow">${toolDetails}<button type="button" class="vUndoBtn" data-vundo="${item.id}">${t("Undo")}</button></div>${voiceErr("undo:" + item.id)}`
                  : `${toolDetails}${voiceErr("undo:" + item.id)}`
                : item.kind === "thinking"
                ? `<details data-event="${item.id}"><summary>
                    <span class="vStepIcon">${ic(item.cancelled ? "close" : item.end ? "check" : "clock")}</span>
                    <span>${esc(t(thinkingTitle))}</span><small>${esc(t(thinkingStatus))}${duration}</small>${ic("right")}
                  </summary><div class="vArgs">${thinkingBody}</div></details>`
                : `<div class="vMessage" data-role="${esc(item.kind)}" aria-label="${esc(item.kind)}">${esc(item.text)}</div>`;
            return `<div class="vEvent"><time>${timing}</time>${result}</div>`;
          })
          .join("");
        const more =
          rows.length > 3
            ? `<button type="button" class="vSessionMore" data-vsession-more="${esc(
                sessionId
              )}" aria-expanded="${open}">${t(open ? "Show less" : "Show more")}</button>`
            : "";
        return header + items + more;
      })
      .join("") +
    (voiceLog.length % 100 === 0 ? `<button type="button" class="vSessionMore vOlderActivity" data-vmore>${t("Load older activity")}</button>` : "")
  );
}
// These are display labels only. The controller still receives the full
// English tool instructions and the original tool IDs from the provider.
const voiceToolLabels = {
  decks: "Choose deck", find_deck: "Find a deck", start: "Study this deck",
  show: "Show answer", rate: "Rate the current card", undo: "Undo",
  replay_audio: "Replay audio", pause_audio: "Pause audio", get_flag: "Read the card flag",
  set_flag: "Set or clear the card flag", mark_card: "Mark or unmark the note", bury_card: "Bury card",
  stats: "Statistics", search: "Search the web", ask: "Ask an LLM", scroll: "Scroll the study page",
  browser_open: "Open side browser", browser_scroll: "Scroll side browser", browser_close: "Close side browser",
  set_size: "Increase, decrease or set the interface size.",
  get_settings: "Read settings and MCP status", update_settings: "Change settings and MCP status",
  close: "Close voice assistant"
};
function voiceSettings() {
  const v = prefs.voice,
    o = v.options,
    sites = assistants.filter(a => prefs.askAI && prefs["also" + a]);
  const tabs = ["Models", "Behavior", "Tools", "History"];
  let body = "";
  if (voiceTab === "Models") {
    body =
      voiceProvider("controller") +
      voiceProvider("speech") +
      voiceField(
        "language",
        "Speech language",
        o.language,
        "Auto · e.g. en-US",
        "Leave blank or enter Auto for quick commands in all languages. A locale like en-GB enables only English quick commands."
      );
  } else if (voiceTab === "Behavior") {
    const selectedSite = sites.includes(o.askDefault) ? o.askDefault : sites[0] || "";
    const wakeOpen = o.wake && expandedVoice.has("wake");
    const badge = name => `<img alt="" src="${prefs.providerIcons[name]}">`;
    body =
      `<section class="vGroup vAskGroup"><div class="vLine">${voiceLabel(
        "Default Ask AI",
        "Used when you say Ask AI without naming a specific assistant. Name another site to override it once."
      )}</div>` +
      (sites.length
        ? `<div class="choices vSiteChoices" role="group" aria-label="${t("Default Ask AI")}">${sites
            .map(
              name =>
                `<button type="button" data-vopt="askDefault" data-value="${esc(name)}" aria-pressed="${
                  selectedSite === name
                }">${badge(name)}${esc(name)}</button>`
            )
            .join("")}</div>`
        : `<small class="vMutedNote">${t("Enable Ask an LLM in Study settings to choose a default.")}</small>`) +
      voiceErr("askDefault") +
      `</section>` +
      bindingRow("voiceSession") +
      voiceSwitch(
        "instantCommands",
        "Run direct commands instantly",
        o.instantCommands !== false,
        "Run recognized commands like “Good”, “Again”, “Hard” and “Show answer” without asking the controller LLM. Turn this off to send them to the controller first. Speech transcription stays the same."
      ) +
      `<div class="prefToggle">${voiceLabel(
        "Wake phrase",
        "Listen for this phrase locally while Anki is running.",
        "v-wake"
      )}<div class="pinActions">${
        o.wake
          ? `<button type="button" data-vexpand="wake" aria-controls="wakeList" aria-expanded="${wakeOpen}">${esc(
              o.phrase
            )} ${ic("down")}</button>`
          : ""
      }<input id="v-wake" type="checkbox" role="switch" data-voice="wake" ${o.wake ? "checked" : ""}></div></div>` +
      (o.speech !== "Local"
        ? `<div class="vNotice" role="status">${t("Wake phrase only works with a Local transcription model — it isn’t active right now.")}</div>`
        : "") +
      (o.wake
        ? `<div class="providerList" id="wakeList" ${wakeOpen ? "" : "inert"}><div>${voiceField(
            "phrase",
            "Phrase",
            o.phrase
          )}${bindingRow("voiceWake")}</div></div>`
        : "") +
      voiceSwitch(
        "visibleOnly",
        "Listen only when Anki is visible",
        o.visibleOnly !== false,
        t("Pause the microphone and wake detection when Anki is hidden, minimized, fully covered or on another workspace. Listening resumes when Anki is visible again.") +
          (v.linux
            ? " " + t("On Linux, visibility detection depends on your desktop configuration. The microphone may stay active when Anki is covered or on another workspace.")
            : "")
      ) +
      voiceChoiceGroup("timeout", "Close when idle", o.timeout, [
        [0, "Off"],
        ...[30, 60, 120, 300, 600].map(seconds => [seconds, timeStr(seconds * 1000)]),
      ]) +
      voiceChoiceGroup("panelStyle", "Panel background", o.panelStyle || "solid", [
        ["solid", "Solid"],
        ["transparent", "Transparent"],
      ]);
  } else if (voiceTab === "Tools") {
    const access = v.access || {};
    const groups = v.toolGroups || [["Tools", Object.keys(v.tools)]];
    const renderRow = k => {
      if (!(k in v.tools)) return "";
      const read = !!access[k];
      return `<label class="mcpTool">
        <span><b>${esc(k)}</b><small>${esc(prefs.lang !== "en" && voiceToolLabels[k] ? t(voiceToolLabels[k]) : v.descriptions[k])}</small></span>
        <span class="access ${read ? "" : "write"}">${t(read ? "Read" : "Write")}</span>
        <input type="checkbox" role="switch" data-voice="tool/${esc(k)}" ${v.tools[k] ? "checked" : ""}>
      </label>`;
    };
    body = `<div class="vTools mcpSettings">${groups
      .map(
        ([title, keys]) =>
          `<section class="vToolGroup"><h3>${esc(t(title))}</h3>${keys.map(renderRow).join("")}</section>`
      )
      .join("")}</div>`;
  } else body = voiceHistory();
  return `<div class="vRoot"><div class="vHeader">${voiceSwitch(
    "enabled",
    "Voice control",
    o.enabled,
    "Use your voice to study and control Anki."
  )}
    ${
      o.enabled && v.setup
        ? `<div class="vNotice" role="alert">${esc(
            t("Voice control won’t work until a controller model and transcriber are configured.") + " " + voiceNotice(v.setup)
          )}</div>`
        : ""
    }
    <nav aria-label="${t("Voice settings")}">${tabs
      .map(tab => `<button type="button" data-vtab="${tab}" aria-pressed="${tab === voiceTab}">${t(tab)}</button>`)
      .join("")}</nav></div>
    <div class="vBody">${voiceErr("global")}${body}</div></div>`;
}
async function voiceDo(op, params = {}, errorTarget = "global") {
  voiceProblem = null;
  try {
    const updated = await voiceRPC(op, params);
    if (op === "set") editingFields.delete(params.name);
    if (updated) prefs.voice = updated;
  } catch (error) {
    voiceSetProblem(errorTarget, error.message);
  }
  if (category !== "Voice" || !$("#preferences")?.open) return;
  drawSettings();
  if (op === "set" && params.value === "Local" && ["controller", "speech"].includes(params.name)) {
    const group = $(`[data-drop="voice:${params.name}"]`)?.closest(".vGroup");
    const progress = group?.querySelector(".vModelProgress");
    if (!progress) return;
    const pane = $("#preferences .settings");
    const bar = progress.getBoundingClientRect();
    const top = $(".vHeader").getBoundingClientRect().bottom;
    const bottom = pane.getBoundingClientRect().bottom;
    if (bar.bottom > bottom) pane.scrollTop += bar.bottom - bottom + 12;
    else if (bar.top < top) pane.scrollTop += bar.top - top - 12;
  }
}
document.addEventListener("change", e => {
  const key = e.target.dataset.voice;
  if (!key) return;
  const value =
    e.target.type === "checkbox"
      ? e.target.checked
      : key === "timeout"
      ? Number(e.target.value)
      : e.target.value;
  if (key === "wake") {
    if (value) expandedVoice.add("wake");
    else expandedVoice.delete("wake");
  }
  voiceDo("set", { name: key, value }, key);
});
document.addEventListener("animationiteration", e => {
  const btn = e.target.closest?.(".vRefreshBtn.spinning");
  if (!btn) return;
  const group = btn.dataset.vrefreshGroup;
  if (!voiceLoading.has(group)) {
    btn.classList.remove("spinning");
  }
});
document.addEventListener("input", e => {
  const search = e.target.closest?.("[data-vmodel-search]");
  if (!search) return;
  const group = search.dataset.vmodelSearch;
  const key = search.dataset.vmodelKey;
  const selected = search.dataset.vmodelSelected;
  const models = voiceLists.get(group) || [];
  const list = search.nextElementSibling;
  if (list) list.innerHTML = voiceModelChoicesHtml(key, selected, models, search.value);
  repositionMenu();
});
document.addEventListener("keydown", e => {
  const search = e.target.closest?.("[data-vmodel-search]");
  if (search) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeMenus();
    } else if (e.key === "Enter") {
      e.preventDefault();
      const first = search.nextElementSibling?.querySelector("button[data-vchoice]");
      if (first) first.click();
    }
    return;
  }
  const fieldInput = e.target.closest?.("[data-vfield]");
  if (fieldInput && e.key === "Enter" && !e.isComposing) {
    e.preventDefault();
    fieldInput.nextElementSibling.click();
    return;
  }
  if (fieldInput && e.key === "Escape") {
    const key = fieldInput.dataset.vfield;
    if (editingFields.has(key)) {
      e.preventDefault();
      e.stopPropagation();
      editingFields.delete(key);
      if (voiceProblem?.target === key) voiceProblem = null;
      if (category === "Voice" && $("#preferences")?.open) drawSettings();
    }
  }
});
document.addEventListener("click", async e => {
  const btn = e.target.closest(".vRoot button");
  if (!btn || btn.hasAttribute("data-record") || btn.hasAttribute("data-drop")) return;
  const d = btn.dataset;
  voiceProblem = null;
  if (d.vexpand) {
    const open = !expandedVoice.has(d.vexpand);
    if (open) expandedVoice.add(d.vexpand);
    else expandedVoice.delete(d.vexpand);
    btn.setAttribute("aria-expanded", String(open));
    document.getElementById(btn.getAttribute("aria-controls")).inert = !open;
    return;
  }
  if (d.vcodes) {
    if (expandedVoiceCodes.has(d.vcodes)) expandedVoiceCodes.delete(d.vcodes);
    else expandedVoiceCodes.add(d.vcodes);
    if (category === "Voice" && $("#preferences")?.open) drawSettings();
    return;
  }
  if ("vreveal" in d) {
    try {
      await voiceRPC("revealModels");
    } catch (error) {
      voiceSetProblem("global", error.message);
      if (category === "Voice" && $("#preferences")?.open) drawSettings();
    }
    return;
  }
  if (d.vsessionMore) {
    if (expandedVoiceSessions.has(d.vsessionMore)) expandedVoiceSessions.delete(d.vsessionMore);
    else expandedVoiceSessions.add(d.vsessionMore);
    if (category === "Voice" && $("#preferences")?.open) drawSettings();
    return;
  }
  if (d.vdeleteModel) {
    if (!(await voiceConfirm(t("Remove") + " " + (d.name || t("Model")) + "?", "Remove"))) return;
    return voiceDo("deleteModel", { id: d.vdeleteModel }, "model:" + d.vdeleteModel);
  }
  if (d.vchoice) {
    closeMenus();
    const key = d.vchoice;
    if (key === "controller/Ollama/model") voiceLists.delete("controller/Ollama");
    const value = key === "timeout" ? Number(d.value) : d.value;
    return voiceDo("set", { name: key, value }, key);
  }
  if (d.vopt) {
    const key = d.vopt;
    const value = key === "timeout" ? Number(d.value) : d.value;
    return voiceDo("set", { name: key, value }, key);
  }
  if (d.vtab) {
    voiceTab = d.vtab;
    if (voiceTab === "History") voiceLog = await voiceRPC("history");
    if (category === "Voice" && $("#preferences")?.open) drawSettings(true);
    return;
  }
  if (d.vedit) {
    editingFields.add(d.vedit);
    if (voiceProblem?.target === d.vedit) voiceProblem = null;
    if (category === "Voice" && $("#preferences")?.open) {
      drawSettings();
      document.getElementById("v-" + d.vedit)?.focus();
    }
    return;
  }
  if (d.vpick || d.vsave) {
    const name = d.vpick || d.vsave;
    const value = d.vpick ? d.id : document.getElementById("v-" + name).value;
    if (d.vsave && (name.endsWith("/key") || name.endsWith("/url"))) {
      const group = name.slice(0, name.lastIndexOf("/"));
      const provider = group.split("/")[1];
      if (name.endsWith("/key") && !value.trim() && !["Ollama", "Custom"].includes(provider)) {
        voiceSetProblem(name, t("Enter an API key."));
        drawSettings();
        return;
      }
      // Invalidate any outstanding response before changing credentials or the endpoint.
      voiceLoading.delete(group);
      voiceLists.delete(group);
      voiceModelErrors.delete(group);
      return voiceDo("set", { name, value }, name);
    }
    return voiceDo("set", { name, value }, d.vpick ? "model:" + d.id : name);
  }
  if (d.vinstall || d.vstop) {
    const id = d.vinstall || d.vstop;
    if (btn.getAttribute("aria-busy") === "true") return;
    btn.setAttribute("aria-busy", "true");
    try {
      const voice = await voiceRPC(d.vstop ? "stopInstall" : "install", { id });
      updateVoiceInstall({ id, voice });
    } catch (error) {
      voiceSetProblem("model:" + id, error.message);
      if (category === "Voice" && $("#preferences")?.open) drawSettings();
    }
    return;
  }
  if (d.vrefresh) {
    const group = d.vrefreshGroup || d.vrefresh + "/" + prefs.voice.options[d.vrefresh];
    return loadVoiceModels(d.vrefresh, group, { force: true });
  }
  if (d.vundo) {
    const id = Number(d.vundo);
    const opened = [...document.querySelectorAll(".vEvent details[open]")].map(el => el.dataset.event);
    btn.disabled = true;
    try {
      const res = await voiceRPC("undoEvent", { id });
      if (res?.event) {
        const index = voiceLog.findIndex(item => item.id === id);
        if (index >= 0) voiceLog[index] = res.event;
      }
      if (voiceProblem?.target === "undo:" + id) voiceProblem = null;
    } catch (error) {
      voiceSetProblem("undo:" + id, error.message || t("Could not revert this action."));
    }
    if (category === "Voice" && $("#preferences")?.open) {
      drawSettings();
      for (const openId of opened)
        document.querySelector(`.vEvent [data-event="${openId}"]`)?.setAttribute("open", "");
    }
    return;
  }
  if ("vdelete" in d || "vmore" in d) {
    if ("vdelete" in d) {
      const all = !d.vdelete;
      if (!(await voiceConfirm(all ? "Delete all voice history?" : "Delete this conversation?", all ? "Clear" : "Delete")))
        return;
      try {
        voiceLog = await voiceRPC("delete", { session: d.vdelete });
        if (all) expandedVoiceSessions.clear();
        else expandedVoiceSessions.delete(d.vdelete);
      } catch (error) {
        voiceSetProblem("history", error.message);
      }
    } else voiceLog.push(...(await voiceRPC("history", { before: voiceLog.at(-1).id })));
    if (category === "Voice" && $("#preferences")?.open) drawSettings();
  }
});
