let definitions;
let loading;

export function preloadScreenLexicon() {
  if (definitions) return Promise.resolve();
  if (!loading) {
    loading = fetch(`${import.meta.env.BASE_URL}screen-words.json`)
      .then(response => response.ok ? response.json() : null)
      .then(data => { definitions = data?.definitions; })
      .catch(() => {})
      .finally(() => { loading = null; });
  }
  return loading;
}

export function localScreenMeaning(text, hinglish, words = definitions) {
  const word = text?.trim().normalize('NFKC').replace(/[’‑]/g, character => character === '’' ? "'" : '-');
  if (hinglish || !words || !word || !/^[a-z][a-z'-]{2,35}$/i.test(word) || word === word.toUpperCase()) return '';
  const key = word.toLowerCase();
  return Object.hasOwn(words, key) ? words[key] : '';
}
