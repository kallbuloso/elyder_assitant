import { createI18n } from 'vue-i18n'
import en from './en'
import ptBR from './pt_BR'

/** Idiomas das configurações (pt-BR, en) → locale do vue-i18n. */
export const LOCALES = { 'pt-BR': 'pt_BR', en: 'en' }
export const LANGUAGE_NAMES = { 'pt-BR': 'Português (Brasil)', en: 'English' }

export const i18n = createI18n({
  legacy: false,
  globalInjection: false,
  locale: 'pt_BR',
  fallbackLocale: 'pt_BR',
  messages: { pt_BR: ptBR, en }
})

export function setUiLanguage(language) {
  const locale = LOCALES[language] || 'pt_BR'
  i18n.global.locale.value = locale
  document.documentElement.lang = language
}
