export const languages = {
  en: "English", it: "Italiano", es: "Español", fr: "Français",
  pt: "Português", de: "Deutsch", hu: "Magyar", pl: "Polski"
};
export const languageKey = "betteranki-language";
export function preferredLanguage(choice) {
  return [choice, ...(navigator.languages || []), navigator.language]
    .map(tag => tag?.split("-")[0].toLowerCase())
    .find(code => Object.hasOwn(languages, code)) || "en";
}

export function savedLanguage() {
  try {
    return localStorage.getItem(languageKey) ||
      JSON.parse(localStorage.getItem("betteranki-study-v1"))?.settings?.language || "auto";
  } catch {
    return "auto";
  }
}

export function saveLanguage(value) {
  try { localStorage.setItem(languageKey, value); } catch { /* Session only. */ }
}
