import { defineStore } from 'pinia'
import { api } from '../bridge'
import { setUiLanguage } from '../locales/i18n'

/** Só valem numa sessão nova: ficam pendentes até "Aplicar" no painel.
 *  O idioma também reconecta, mas é aplicado na hora pelo menu rápido. */
export const APPLY_KEYS = ['assistant_name', 'user_name', 'voice', 'model']

const DEFAULTS = {
  language: 'pt-BR',
  theme: 'dark',
  assistant_name: 'Elyder',
  user_name: '',
  voice: '',
  model: 'gemini-3.8-live',
  mic_device: '', // nome do aparelho; '' = padrão do sistema
  speaker_device: '',
  half_duplex: '1'
}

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
    (v) =>
      (!gender || v.gender === gender) &&
      (!pitch || v.pitch === pitch) &&
      (!query || `${v.name} ${v.description} ${v.context} ${v.accent || ''} ${v.persona || ''} ${v.id}`.toLowerCase().includes(query))
  )
}

export const useSettingsStore = defineStore('settings', {
  state: () => ({
    loaded: false,
    online: true,
    open: false,
    tab: 'identity', // aba do painel: identity | voice | model | key
    switchingLanguage: false,
    applied: { ...DEFAULTS },
    draft: { ...DEFAULTS },
    sources: {},
    key: { saved: true, vault: true }, // a chave em si nunca chega aqui
    savingKey: false,
    applying: false,
    models: { items: [], stale: false, error: '', loading: false },
    voices: {}, // por idioma: { items, stale, error, loading }
    filter: { q: '', gender: '', pitch: '' },
    audio: { inputs: [], outputs: [], missing: { mic: false, speaker: false }, saving: false },
    sample: { id: '', state: '' } // state: loading | playing
  }),

  getters: {
    pending: (s) => APPLY_KEYS.filter((k) => s.draft[k] !== s.applied[k]),
    /** Nome mostrado na tela: o rascunho, para ver a mudança enquanto digita. */
    displayName: (s) => s.draft.assistant_name.trim() || s.applied.assistant_name,
    nameValid: (s) => s.draft.assistant_name.trim().length > 0,
    voiceMismatch: (s) => !voiceFits(s.draft.voice, s.draft.language),
    /** O modelo do rascunho aceita vozes nativas? Sem a lista de modelos não bloqueia: o app confere ao aplicar. */
    nativeOk: (s) => s.models.items.find((m) => m.id === s.draft.model)?.native_voices !== false,
    /** Modelo que aceita vozes nativas, para oferecer a troca. */
    nativeModel: (s) => s.models.items.find((m) => m.native_voices) || null,
    /** Voz nativa escolhida num modelo que falaria com a voz padrão. */
    voiceUnsupported() {
      return !!voiceLanguage(this.draft.voice) && !this.nativeOk
    }
  },

  actions: {
    async load() {
      const r = await api.getSettings()
      if (!r?.values) return
      this.applied = { ...DEFAULTS, ...r.values }
      this.draft = { ...this.applied }
      this.sources = r.sources || {}
      this.online = r.online !== false
      if (r.key) this.key = r.key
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

    /** Testa e guarda a chave. Devolve { error } ou { warning } (Cofre indisponível). */
    async setApiKey(key) {
      if (this.savingKey) return { error: '' }
      this.savingKey = true
      try {
        const r = await api.setApiKey(key)
        if (!r?.ok) return { error: r?.error || 'erro desconhecido' }
        const wasRunning = this.key.saved
        await this.load() // catálogo e status novos
        if (!wasRunning) this.models = { items: [], stale: false, error: '', loading: false }
        return { warning: r.warning || '' }
      } finally {
        this.savingKey = false
      }
    },

    async removeApiKey() {
      const r = await api.removeApiKey()
      if (!r?.ok) return r?.error || 'erro desconhecido'
      this.open = false
      await this.load()
      return ''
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

    async loadAudio() {
      const r = await api.audioDevices()
      if (r?.inputs) Object.assign(this.audio, { inputs: r.inputs, outputs: r.outputs, missing: r.missing })
    },

    /** Microfone, alto-falante e meio-duplex valem na hora (sem reconectar).
     *  Devolve '' ou a mensagem de erro (o aparelho anterior continua). */
    async setAudio(patch) {
      const clean = Object.fromEntries(Object.entries(patch).map(([k, v]) => [k, typeof v === 'boolean' ? (v ? '1' : '0') : v]))
      this.audio.saving = true
      try {
        const r = await api.setAudio(clean)
        if (!r?.ok) return r?.error || 'erro desconhecido'
        Object.assign(this.applied, clean)
        Object.assign(this.draft, clean)
        for (const k of Object.keys(clean)) this.sources[k] = 'tela'
        if (r.inputs) Object.assign(this.audio, { inputs: r.inputs, outputs: r.outputs, missing: r.missing })
        return ''
      } finally {
        this.audio.saving = false
      }
    },

    /** Apaga a conversa e começa do zero. Devolve { error } ou { warning }. */
    async clearConversation() {
      const r = await api.clearConversation()
      if (!r?.ok) return { error: r?.error || 'erro desconhecido' }
      return { warning: r.warning || '' }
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
