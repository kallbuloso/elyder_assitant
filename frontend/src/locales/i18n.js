import { createI18n } from 'vue-i18n'
import ptBR from './pt_BR'

export const locale = 'pt_BR'

export const createAppI18n = () =>
  createI18n({
    legacy: false,
    globalInjection: false,
    locale,
    fallbackLocale: locale,
    messages: { [locale]: ptBR }
  })
