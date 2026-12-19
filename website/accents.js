// Keep appearance changes independent of collection updates, which end active reviews.
export const accentKey = "betteranki-accent";

export function savedAccent(palettes) {
  try {
    const saved = localStorage.getItem(accentKey) ||
      JSON.parse(localStorage.getItem("betteranki-study-v1"))?.settings?.accent;
    if (Object.hasOwn(palettes, saved)) return saved;
  } catch {
    // Storage is unavailable or the sample collection is unreadable.
  }
  return "orange";
}

export function saveAccent(value) {
  try { localStorage.setItem(accentKey, value); } catch { /* Session only. */ }
}
