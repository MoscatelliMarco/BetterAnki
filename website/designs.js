// Keep design changes independent of collection updates, which end active reviews.
export const designKey = "betteranki-design";
export const designs = ["swiss", "still", "native"];

export function normalizeDesign(value) {
  if (value === "steel") return "still";
  return designs.includes(value) ? value : null;
}

export function savedDesign() {
  try {
    const saved = localStorage.getItem(designKey) ||
      JSON.parse(localStorage.getItem("betteranki-study-v1"))?.settings?.design;
    return normalizeDesign(saved) || "swiss";
  } catch {
    // Storage is unavailable or the sample collection is unreadable.
    return "swiss";
  }
}

export function saveDesign(value) {
  const next = normalizeDesign(value);
  if (!next) return;
  try { localStorage.setItem(designKey, next); } catch { /* Session only. */ }
}
