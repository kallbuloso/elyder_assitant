import { defineStore } from 'pinia'
import { api } from '../bridge'
import { setUiLanguage } from '../locales/i18n'

/** Só valem numa sessão nova: ficam pendentes até "Aplicar" no painel.
 *  O idioma também reconecta, mas é aplicado na hora pelo menu rápido. */
export const APPLY_KEYS = ['assistant_name', 'user_name', 'voice', 'model']

const DEFAULTS = { language: 'pt-BR', theme: 'dark', assistant_name: 'Elyder', user_name: '', voice: '', model: 'gemini-3.8-live' }

/** Prefixo de idioma no id da voz (pt-br-advisor-1 → pt-BR); clássicas não têm. */
export function voiceLanguage(id) {
  const m = /^([a-z]{2})-([a-z]{2,3})-/.exec(id || '')
  return m ? `${m[1]}-${m[2].toUpperCase()}` : ''
}

/** Idioma da voz bate com o da conversa? (en ↔ en-US/en-GB…; clássicas servem para tudo) */
export function voiceFits(id, language) {
  const v = voiceLanguage(id)
  if (!v) return true
  return language === 'en' ? v.startsWith('en-') : v === language
}

export function filterVoices(items, { q = '', gender = '', pitch = '' } = {}) {
  const query = q.trim().toLowerCase()
  return items.filter(
    (v) => (!gender || v.gender === gender) && (!pitch || v.pitch === pitch) && (!query || `${v.name} ${v.description} ${v.context} ${v.id}`.toLowerCase().includes(query))
  )
}

export const useSettingsStore = defineStore('settings', {
  state: () => ({
    loaded: false,
    online: true,
    open: false,
    tab: 'identity', // aba do painel: identity | voice | model
    switchingLanguage: false,
    applied: { ...DEFAULTS },
    draft: { ...DEFAULTS },
    sources: {},
    applying: false,
    models: { items: [], stale: false, error: '', loading: false },
    voices: {}, // por idioma: { items, stale, error, loading }
    filter: { q: '', gender: '', pitch: '' },
    sample: { id: '', state: '' } // state: loading | playing
  }),

  getters: {
    pending: (s) => APPLY_KEYS.filter((k) => s.draft[k] !== s.applied[k]),
    /** Nome mostrado na tela: o rascunho, para ver a mudança enquanto digita. */
    displayName: (s) => s.draft.assistant_name.trim() || s.applied.assistant_name,
    nameValid: (s) => s.draft.assistant_name.trim().length > 0,
    voiceMismatch: (s) => !voiceFits(s.draft.voice, s.draft.language)
  },

  actions: {
    async load() {
      const r = await api.getSettings()
      if (!r?.values) return
      this.applied = { ...DEFAULTS, ...r.values }
      this.draft = { ...this.applied }
      this.sources = r.sources || {}
      this.online = r.online !== false
      this.loaded = true
      setUiLanguage(this.draft.language)
    },

    async setTheme(theme) {
      this.applied.theme = theme
      this.draft.theme = theme
      this.sources.theme = 'tela'
      await api.saveSettings({ theme })
    },

    /** Troca tela e conversa juntas, na hora (reconecta). Devolve '' ou a mensagem de erro;
     *  com erro, a tela volta ao idioma anterior. */
    async setLanguage(language) {
      const previous = this.applied.language
      if (language === previous || this.switchingLanguage) return ''
      this.switchingLanguage = true
      setUiLanguage(language)
      try {
        const r = await api.apply({ language })
        if (!r?.ok) {
          setUiLanguage(previous)
          return r?.error || 'erro desconhecido'
        }
        this.applied.language = language
        this.draft.language = language
        this.sources.language = 'tela'
        this.loadVoices(language)
        return ''
      } finally {
        this.switchingLanguage = false
      }
    },

    openPanel(tab = this.tab) {
      this.tab = tab
      this.open = true
    },

    undo() {
      this.draft = { ...this.applied }
    },

    /** Devolve '' se aplicou ou a mensagem de erro (a configuração anterior continua). */
    async apply() {
      if (!this.pending.length || !this.nameValid || this.applying) return ''
      const patch = Object.fromEntries(this.pending.map((k) => [k, typeof this.draft[k] === 'string' ? this.draft[k].trim() : this.draft[k]]))
      this.applying = true
      try {
        const r = await api.apply(patch)
        if (!r?.ok) return r?.error || 'erro desconhecido'
        Object.assign(this.applied, patch)
        Object.assign(this.draft, patch)
        for (const k of Object.keys(patch)) this.sources[k] = 'tela'
        return ''
      } finally {
        this.applying = false
      }
    },

    async loadModels(force = false) {
      if (this.models.loading || (this.models.items.length && !force)) return
      this.models.loading = true
      this.models.error = ''
      try {
        const r = await api.models()
        if (r?.error) this.models.error = r.error
        else Object.assign(this.models, { items: r.items, stale: !!r.stale })
      } finally {
        this.models.loading = false
      }
    },

    async loadVoices(language = this.draft.language, force = false) {
      const cur = this.voices[language]
      if (cur && (cur.loading || (cur.items.length && !force))) return
      this.voices[language] = { items: cur?.items || [], stale: false, error: '', loading: true }
      const entry = this.voices[language]
      try {
        const r = await api.voices(language)
        if (r?.error) entry.error = r.error
        else Object.assign(entry, { items: r.items, stale: !!r.stale })
      } finally {
        entry.loading = false
      }
    },

    /** Busca a amostra (gera na primeira vez) e devolve o data URL; o componente toca. */
    async fetchSample(voiceId) {
      this.sample = { id: voiceId, state: 'loading' }
      const r = await api.voiceSample(voiceId, this.displayName, this.draft.language)
      if (this.sample.id !== voiceId) return ''
      if (r?.error || !r?.url) {
        this.sample = { id: '', state: '' }
        throw new Error(r?.error || 'sem áudio')
      }
      this.sample.state = 'playing'
      return r.url
    }
  }
})
