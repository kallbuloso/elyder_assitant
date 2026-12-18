import { defineStore } from 'pinia'
import { api } from '../bridge'
import { setUiLanguage } from '../locales/i18n'

/** Cada item da janela de Configurações edita um rascunho e só grava ao "Aplicar". */
export const PAGE_KEYS = {
  global: ['theme', 'mic_device', 'speaker_device', 'half_duplex', 'language'],
  assistant: ['assistant_name', 'user_name', 'voice', 'model'],
  connections: [] // cada conexão testa e salva sozinha (Slice 08): nada fica pendente
}
export const APPLY_KEYS = PAGE_KEYS.assistant
/** Abas de cada item e as chaves que cada aba edita (para o ponto de pendência). */
export const PAGE_TABS = {
  global: { theme: ['theme'], language: ['language'], audio: ['mic_device', 'speaker_device', 'half_duplex'] },
  assistant: { identity: ['assistant_name', 'user_name'], voice: ['voice'], model: ['model'], conversation: [], key: [] },
  connections: { memory: [] }
}
const AUDIO_KEYS = ['mic_device', 'speaker_device', 'half_duplex']
const clean = (v) => (typeof v === 'string' ? v.trim() : v)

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
    page: 'global', // item da janela: global | assistant | connections
    tabs: { global: 'theme', assistant: 'identity', connections: 'memory' }, // última aba de cada item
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
    /** Mudanças do Assistente ainda não aplicadas. */
    pending: (s) => APPLY_KEYS.filter((k) => s.draft[k] !== s.applied[k]),
    pendingGlobal: (s) => PAGE_KEYS.global.filter((k) => s.draft[k] !== s.applied[k]),
    /** Pendências do item: pendingOf('global') | pendingOf('assistant'). */
    pendingOf() {
      return (page) => (page === 'global' ? this.pendingGlobal : page === 'assistant' ? this.pending : [])
    },
    tabPending() {
      return (page, tab) => (PAGE_TABS[page][tab] || []).some((k) => this.pendingOf(page).includes(k))
    },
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

    /** Aplica o rascunho do Global nesta ordem: tema → áudio → idioma (o idioma reconecta, por
     *  isso vai por último). Para na primeira falha; o que veio antes continua aplicado.
     *  Devolve { error: '', step: '' } ou { error, step } com a aba que falhou. */
    async applyGlobal() {
      const pending = this.pendingGlobal
      if (!pending.length || this.applying) return { error: '', step: '' }
      this.applying = true
      try {
        if (pending.includes('theme')) {
          const theme = this.draft.theme
          const r = await api.saveSettings({ theme })
          if (r && r.ok === false) return { error: r.error || 'erro desconhecido', step: 'theme' }
          this.applied.theme = theme
          this.sources.theme = 'tela'
        }
        const audio = AUDIO_KEYS.filter((k) => pending.includes(k))
        if (audio.length) {
          const error = await this.setAudio(Object.fromEntries(audio.map((k) => [k, this.draft[k]])))
          if (error) return { error, step: 'audio' }
        }
        if (pending.includes('language')) {
          const language = this.draft.language
          this.switchingLanguage = true
          try {
            const r = await api.apply({ language })
            if (!r?.ok) return { error: r?.error || 'erro desconhecido', step: 'language' }
          } finally {
            this.switchingLanguage = false
          }
          this.applied.language = language
          this.sources.language = 'tela'
          setUiLanguage(language)
          this.loadVoices(language)
        }
        return { error: '', step: '' }
      } finally {
        this.applying = false
      }
    },

    /** Joga fora o rascunho de um item (ou de todos). */
    discard(page) {
      const keys = page ? PAGE_KEYS[page] : Object.keys(this.applied)
      for (const k of keys) this.draft[k] = this.applied[k]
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

    /** Abre a janela; sem argumentos, no último item e aba usados. */
    openSettings(page = this.page, tab = this.tabs[page]) {
      this.discard() // rascunho que ficou de uma janela fechada por fora (limpar, remover chave)
      this.page = page
      this.tabs[page] = tab
      this.open = true
    },

    /** Fecha sem perguntar (limpar conversa, remover chave): o rascunho é descartado. */
    closeSettings() {
      this.discard()
      this.open = false
    },

    undo() {
      this.discard('assistant')
    },

    /** Devolve '' se aplicou ou a mensagem de erro (a configuração anterior continua). */
    async apply() {
      if (!this.pending.length || !this.nameValid || this.applying) return ''
      const patch = Object.fromEntries(this.pending.map((k) => [k, clean(this.draft[k])]))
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

    /** Microfone, alto-falante e meio-duplex (sem reconectar). Chamado pelo applyGlobal().
     *  Devolve '' ou a mensagem de erro (o aparelho anterior continua). */
    async setAudio(patch) {
      const values = Object.fromEntries(Object.entries(patch).map(([k, v]) => [k, typeof v === 'boolean' ? (v ? '1' : '0') : v]))
      this.audio.saving = true
      try {
        const r = await api.setAudio(values)
        if (!r?.ok) return r?.error || 'erro desconhecido'
        Object.assign(this.applied, values)
        Object.assign(this.draft, values)
        for (const k of Object.keys(values)) this.sources[k] = 'tela'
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
