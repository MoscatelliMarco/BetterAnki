// Browser demo preview for Voice control (desktop-only feature).
let voiceTab = "Preview";
const demoMicSvg =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
  'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>' +
  '<path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg>';

function voiceSettings() {
  const style = prefs.voice?.panelStyle === "transparent" ? "transparent" : "solid";
  const hint = demoText("Voice control requires Anki Desktop. Preview the panel here to see how it appears while you study.");
  const examples = [
    demoText("Local: Apple Speech, Whisper, Parakeet Ultra, Cohere Transcribe 2"),
    demoText("Cloud: OpenAI, Claude, Gemini, Deepgram, Ollama")
  ];
  return `<div class="vRoot">
    <div class="vHeader">
      <label class="prefToggle"><span>${esc(t("Voice control"))}</span>
        <input type="checkbox" role="switch" disabled></label>
    </div>
    <div class="vBody">
      <div class="vGroup">
        <div class="mcpSetup vDemoSetup">
          <span>${esc(hint)}</span>
          <button type="button" class="vBtn" data-preview-voice>${demoMicSvg}<span>${esc(demoText("Preview voice panel"))}</span></button>
        </div>
      </div>
      <div class="vGroup">
        ${bindingRow("voiceSession")}
        <div class="petChoice vChoiceRow">
          ${voiceDemoLabel("Panel background")}
          <div class="choices" role="group" aria-label="${esc(t("Panel background"))}">
            ${[["solid", "Solid"], ["transparent", "Transparent"]].map(([value, name]) =>
              `<button type="button" data-voice-panel-style="${value}" aria-pressed="${style === value}">${esc(t(name))}</button>`
            ).join("")}
          </div>
        </div>
      </div>
      <div class="vGroup vDemoModels">
        <div class="vLine">${voiceDemoLabel("Models")}</div>
        ${examples.map(line => `<small class="vMutedNote">${esc(line)}</small>`).join("")}
      </div>
    </div>
  </div>`;
}

function voiceDemoLabel(title) {
  return `<span class="vLabelText"><span>${esc(t(title))}</span></span>`;
}

function voiceDemoContent() {
  const shortcut = prefs.keys.voiceSession?.[0];
  const commands = [
    demoText("Show answer"),
    demoText("Good"),
    demoText("Find my astronomy deck"),
    demoText("Ask AI"),
    demoText("How am I doing?"),
    demoText("Undo")
  ];
  const transparent = prefs.voice?.panelStyle === "transparent";
  return {
    transparent,
    html: `<div class="baVoiceDemoHead">
      <span class="baVoiceDemoDot" aria-hidden="true"></span>
      <span class="baVoiceDemoStatus">${esc(t("Voice control"))}</span>
      <button type="button" class="baVoiceDemoClose" data-close-voice aria-label="${esc(t("Close voice assistant"))}">${ic("close")}</button>
    </div>
    <div class="baVoiceDemoBody">
      <div class="baVoiceDemoIcon" aria-hidden="true">${demoMicSvg}</div>
      <h3>${esc(demoText("Voice control in Anki Desktop"))}</h3>
      <p>${esc(demoText("Voice control isn’t available in the browser demo. On desktop, speak to perform actions—flip and rate cards, search decks, look up words, check stats, and undo changes."))}</p>
      <div class="baVoiceDemoExamples">
        ${commands.map(cmd => `<span>“${esc(cmd)}”</span>`).join("")}
      </div>
      <div class="baVoiceDemoFoot">
        <small>${esc(demoText("Nothing is recorded in this demo."))}</small>
        ${shortcut ? `<span class="lookupCaps">${keyCaps(shortcut)}</span>` : ""}
      </div>
    </div>`
  };
}

function openVoiceDemo() {
  let panel = $("#ba-voice-demo");
  if (!panel) {
    panel = document.createElement("aside");
    panel.id = "ba-voice-demo";
    panel.setAttribute("popover", "manual");
    panel.setAttribute("aria-label", t("Voice control"));
    panel.onclick = event => {
      event.stopPropagation();
      if (event.target.closest("[data-close-voice]")) closeVoiceDemo();
    };
    $("#swiss").append(panel);
  }
  const { transparent, html } = voiceDemoContent();
  panel.dataset.panelStyle = transparent ? "transparent" : "solid";
  panel.setAttribute("aria-label", t("Voice control"));
  panel.innerHTML = html;
  if (!panel.matches(":popover-open")) panel.showPopover();
}

function closeVoiceDemo() {
  const panel = $("#ba-voice-demo");
  if (!panel) return;
  if (panel.matches(":popover-open")) panel.hidePopover();
  panel.remove();
}

function toggleVoiceDemo() {
  if ($("#ba-voice-demo")?.matches(":popover-open")) closeVoiceDemo();
  else openVoiceDemo();
}

function syncVoiceDemo() {
  const panel = $("#ba-voice-demo");
  if (!panel?.matches(":popover-open")) return;
  const { transparent, html } = voiceDemoContent();
  panel.dataset.panelStyle = transparent ? "transparent" : "solid";
  panel.setAttribute("aria-label", t("Voice control"));
  panel.innerHTML = html;
}

function voiceDemoKey(event, key) {
  if (event.isComposing || recording || $("#ba-finder")) return false;
  if (event.key === "Escape" && $("#ba-voice-demo")?.matches(":popover-open")) {
    event.preventDefault();
    event.stopImmediatePropagation();
    closeVoiceDemo();
    return true;
  }
  if (prefs.keys.voiceSession?.includes(key)) {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!event.repeat) toggleVoiceDemo();
    return true;
  }
  return false;
}

document.addEventListener("click", event => {
  if (event.target.closest("[data-preview-voice]")) {
    event.stopImmediatePropagation();
    if ($("#preferences")?.open) closeSettings();
    openVoiceDemo();
    return;
  }
  const styleBtn = event.target.closest("[data-voice-panel-style]");
  if (styleBtn) {
    event.stopImmediatePropagation();
    const next = styleBtn.dataset.voicePanelStyle;
    if (next === "solid" || next === "transparent") {
      webAction("pref", { name: "voicePanelStyle", value: next });
      drawSettings();
      syncVoiceDemo();
    }
  }
}, true);

document.addEventListener("keydown", event => {
  if (session || recording || $("#ba-finder")) return;
  voiceDemoKey(event, chord(event));
}, true);
