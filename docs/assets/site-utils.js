export function detectLanguage(languages = []) {
  const values = Array.isArray(languages) ? languages : [];
  for (const lang of values) {
    if (String(lang).toLowerCase().startsWith('pt')) return 'pt-PT';
  }
  return 'en-GB';
}

export function sortDatesDesc(dates = []) {
  return [...dates].sort((a, b) => String(b).localeCompare(String(a)));
}
