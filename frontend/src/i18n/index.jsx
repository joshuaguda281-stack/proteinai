import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import en from '../locales/en.json'

// Message files live in src/locales. Kiswahili is planned: add locales/sw.json and list it in LOCALES.
// Until then every key falls back to English, and a missing key shows the key itself so gaps are easy to spot.
export const LOCALES = { en }
export const DEFAULT_LANG = 'en'
const STORAGE_KEY = 'proteinai.lang'

export function translate(messages, key, params) {
  const template = messages[key] ?? LOCALES[DEFAULT_LANG][key] ?? key
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match))
}

function readStoredLang() {
  try {
    const stored = typeof window !== 'undefined' ? window.localStorage.getItem(STORAGE_KEY) : null
    return stored && LOCALES[stored] ? stored : DEFAULT_LANG
  } catch {
    return DEFAULT_LANG
  }
}

function makeApi(lang, setLang) {
  const messages = LOCALES[lang] ?? LOCALES[DEFAULT_LANG]
  return {
    lang,
    setLang,
    t: (key, params) => translate(messages, key, params),
    // Numbers and dates follow the language, so the same code serves every locale.
    formatNumber: (value, options) => new Intl.NumberFormat(lang, options).format(value),
    formatDate: (value, options) => new Intl.DateTimeFormat(lang, options).format(new Date(value)),
    formatCurrency: (value, currency = 'KES') => new Intl.NumberFormat(lang, { style: 'currency', currency }).format(value),
  }
}

// A working default, so components render in tests and anywhere without a provider.
const I18nContext = createContext(makeApi(DEFAULT_LANG, () => {}))

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(readStoredLang)
  const setLang = useCallback(next => {
    if (!LOCALES[next]) return
    setLangState(next)
    try {
      window.localStorage.setItem(STORAGE_KEY, next)
    } catch {
      /* private mode: the choice just is not remembered */
    }
  }, [])
  const api = useMemo(() => makeApi(lang, setLang), [lang, setLang])
  return <I18nContext.Provider value={api}>{children}</I18nContext.Provider>
}

export function useT() {
  return useContext(I18nContext)
}
