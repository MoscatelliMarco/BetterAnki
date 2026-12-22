function chord(e) {
  if (["Control","Meta","Shift","Alt","AltGraph","Dead","Process"].includes(e.key)) return "";
  const key = e.key === " " ? "Space" : e.key.length === 1 ? e.key.toUpperCase() : e.key.replace(/^Arrow/, "");
  return [(prefs.mac ? e.ctrlKey : e.metaKey) && "Meta", (prefs.mac ? e.metaKey : e.ctrlKey) && "Ctrl",
    e.altKey && "Alt", e.shiftKey && "Shift", key].filter(Boolean).join("+");
}
