import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const apply = vi.fn()
const saveSettings = vi.fn(async () => ({ ok: true }))
const setApiKey = vi.fn()
const removeApiKey = vi.fn()
const setAudio = vi.fn()
const clearConversation = vi.fn()
let keyState = { saved: true, vault: true }
vi.mock('../src/bridge', () => ({
  api: {
    getSettings: async () => ({
      values: { language: 'pt-BR', theme: 'dark', assistant_name: 'Elyder', user_name: '', voice: 'kore', model: 'gemini-3.8-live' },
      sources: { assistant_name: 'importado' },
      online: keyState.saved,
      key: { ...keyState }
    }),
    saveSettings: (patch) => saveSettings(patch),
    apply: (patch) => apply(patch),
    setApiKey: (key) => setApiKey(key),
    removeApiKey: () => removeApiKey(),
    setAudio: (patch) => setAudio(patch),
    clearConversation: () => clearConversation()
  }
}))

const { filterVoices, useSettingsStore, voiceFits, voiceLanguage } = await import('../src/Stores/settings')
const { i18n } = await import('../src/locales/i18n')

describe('settings store', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    keyState = { saved: true, vault: true }
    apply.mockReset()
    saveSettings.mockClear()
    setAudio.mockReset()
    setApiKey.mockReset()
    removeApiKey.mockReset()
    await useSettingsStore().load()
  })

  it('cada item tem as próprias pendências', async () => {
    const s = useSettingsStore()
    s.draft.theme = 'light'
    s.draft.mic_device = 'USB'
    expect(s.pendingOf('global')).toEqual(['theme', 'mic_device'])
    expect(s.pendingOf('assistant')).toEqual([])
    expect(s.tabPending('global', 'audio')).toBe(true)
    expect(s.tabPending('global', 'language')).toBe(false)
    s.draft.assistant_name = 'Sofia'
    s.draft.voice = 'pt-br-advisor-1'
    expect(s.pending).toEqual(['assistant_name', 'voice'])
    expect(s.displayName).toBe('Sofia')
    s.discard('global') // Desfazer do Global não mexe no Assistente
    expect(s.pendingOf('global')).toEqual([])
    expect(s.pending).toEqual(['assistant_name', 'voice'])
  })

  it('nada do Global muda antes de aplicar', async () => {
    const s = useSettingsStore()
    s.draft.theme = 'light'
    s.draft.language = 'en'
    expect(s.applied.theme).toBe('dark')
    expect(i18n.global.locale.value).toBe('pt_BR')
    expect(saveSettings).not.toHaveBeenCalled()
    expect(apply).not.toHaveBeenCalled()
  })

  it('aplicar o Global segue tema → áudio → idioma', async () => {
    const s = useSettingsStore()
    s.loadVoices = () => {}
    const calls = []
    saveSettings.mockImplementationOnce(async (p) => (calls.push(['tema', p]), { ok: true }))
    setAudio.mockImplementationOnce(async (p) => (calls.push(['áudio', p]), { ok: true }))
    apply.mockImplementationOnce(async (p) => (calls.push(['idioma', p]), { ok: true }))
    Object.assign(s.draft, { language: 'en', half_duplex: '0', theme: 'light' })
    expect(await s.applyGlobal()).toEqual({ error: '', step: '' })
    expect(calls).toEqual([
      ['tema', { theme: 'light' }],
      ['áudio', { half_duplex: '0' }],
      ['idioma', { language: 'en' }]
    ])
    expect(s.applied).toMatchObject({ theme: 'light', half_duplex: '0', language: 'en' })
    expect(i18n.global.locale.value).toBe('en')
    expect(s.pendingOf('global')).toEqual([])
    i18n.global.locale.value = 'pt_BR'
  })

  it('se o idioma falha, tema e áudio ficam e só o idioma continua pendente', async () => {
    const s = useSettingsStore()
    setAudio.mockResolvedValueOnce({ ok: true })
    apply.mockResolvedValueOnce({ ok: false, error: 'sem conexão' })
    Object.assign(s.draft, { theme: 'light', mic_device: 'USB', language: 'en' })
    expect(await s.applyGlobal()).toEqual({ error: 'sem conexão', step: 'language' })
    expect(s.applied).toMatchObject({ theme: 'light', mic_device: 'USB', language: 'pt-BR' })
    expect(s.pendingOf('global')).toEqual(['language'])
    expect(i18n.global.locale.value).toBe('pt_BR') // a tela não mudou de idioma
  })

  it('se o áudio falha, o idioma nem é tentado', async () => {
    const s = useSettingsStore()
    setAudio.mockResolvedValueOnce({ ok: false, error: 'aparelho ocupado' })
    Object.assign(s.draft, { mic_device: 'USB', language: 'en' })
    expect(await s.applyGlobal()).toEqual({ error: 'aparelho ocupado', step: 'audio' })
    expect(apply).not.toHaveBeenCalled()
    expect(s.pendingOf('global')).toEqual(['mic_device', 'language'])
  })

  it('abrir de novo descarta o que ficou de uma janela fechada por fora', async () => {
    const s = useSettingsStore()
    s.openSettings('assistant', 'voice')
    expect([s.open, s.page, s.tabs.assistant]).toEqual([true, 'assistant', 'voice'])
    s.draft.assistant_name = 'Sofia'
    s.closeSettings()
    expect(s.pending).toEqual([])
    s.openSettings()
    expect([s.page, s.tabs.assistant]).toEqual(['assistant', 'voice']) // volta onde estava
  })

  it('aplicar com sucesso vira o valor aplicado; com erro, continua pendente', async () => {
    const s = useSettingsStore()
    s.draft.model = 'gemini-4-live'
    apply.mockResolvedValueOnce({ ok: false, error: 'modelo recusado' })
    expect(await s.apply()).toBe('modelo recusado')
    expect(s.applied.model).toBe('gemini-3.8-live')
    expect(s.pending).toEqual(['model'])

    apply.mockResolvedValueOnce({ ok: true })
    expect(await s.apply()).toBe('')
    expect(apply).toHaveBeenLastCalledWith({ model: 'gemini-4-live' })
    expect(s.applied.model).toBe('gemini-4-live')
    expect(s.sources.model).toBe('tela')
    expect(s.pending).toEqual([])
  })

  it('sem nome não aplica', async () => {
    const s = useSettingsStore()
    s.draft.assistant_name = '   '
    expect(s.nameValid).toBe(false)
    expect(await s.apply()).toBe('')
    expect(apply).not.toHaveBeenCalled()
  })
})

describe('chave da API', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    setApiKey.mockReset()
    removeApiKey.mockReset()
  })

  it('sem chave: carrega offline; chave recusada mantém; aceita liga tudo', async () => {
    keyState = { saved: false, vault: false }
    const s = useSettingsStore()
    await s.load()
    expect(s.key.saved).toBe(false)
    expect(s.online).toBe(false)

    setApiKey.mockResolvedValueOnce({ ok: false, error: 'a API recusou esta chave' })
    expect(await s.setApiKey('errada')).toEqual({ error: 'a API recusou esta chave' })
    expect(s.key.saved).toBe(false)

    setApiKey.mockImplementationOnce(async () => {
      keyState = { saved: true, vault: true }
      return { ok: true, warning: '' }
    })
    expect(await s.setApiKey('AIza-certa')).toEqual({ warning: '' })
    expect(setApiKey).toHaveBeenLastCalledWith('AIza-certa')
    expect(s.key.saved).toBe(true)
    expect(s.online).toBe(true)
    expect(JSON.stringify(s.$state)).not.toContain('AIza-certa') // a chave não fica no store
  })

  it('remover fecha o painel e volta para sem chave', async () => {
    const s = useSettingsStore()
    await s.load()
    s.open = true
    removeApiKey.mockImplementationOnce(async () => {
      keyState = { saved: false, vault: false }
      return { ok: true }
    })
    expect(await s.removeApiKey()).toBe('')
    expect(s.open).toBe(false)
    expect(s.key.saved).toBe(false)
  })
})

describe('vozes', () => {
  const voices = [
    { id: 'pt-br-advisor-1', name: 'Advisor 1', gender: 'female', pitch: 'medium', description: 'Lawyer from Brazil', context: 'Enterprise Agent' },
    { id: 'pt-br-tutor-2', name: 'Tutor 2', gender: 'male', pitch: 'low', description: 'Teacher', context: 'Conversational / Edu' },
    { id: 'kore', name: 'Kore', gender: 'female', pitch: 'medium', description: 'Firm', context: '' }
  ]

  it('filtra por gênero, tom e busca', () => {
    expect(filterVoices(voices, { gender: 'female' }).map((v) => v.id)).toEqual(['pt-br-advisor-1', 'kore'])
    expect(filterVoices(voices, { pitch: 'low' }).map((v) => v.id)).toEqual(['pt-br-tutor-2'])
    expect(filterVoices(voices, { q: 'lawyer' }).map((v) => v.id)).toEqual(['pt-br-advisor-1'])
  })

  it('reconhece o idioma da voz', () => {
    expect(voiceLanguage('pt-br-advisor-1')).toBe('pt-BR')
    expect(voiceLanguage('kore')).toBe('')
    expect(voiceFits('kore', 'en')).toBe(true)
    expect(voiceFits('pt-br-advisor-1', 'en')).toBe(false)
    expect(voiceFits('en-us-tutor-1', 'en')).toBe(true)
    expect(voiceFits('en-gb-tutor-1', 'pt-BR')).toBe(false)
  })

  it('voz nativa só vale no modelo que a aceita', async () => {
    const s = useSettingsStore()
    await s.load()
    s.draft.voice = 'pt-br-advisor-10'
    expect(s.voiceUnsupported).toBe(false) // sem a lista de modelos, não bloqueia
    s.models.items = [
      { id: 'gemini-3.8-live', name: 'Gemini 3.8 Live', native_voices: false },
      { id: 'gemini-4-live', name: 'Gemini 4 Live', native_voices: true }
    ]
    expect(s.nativeOk).toBe(false)
    expect(s.voiceUnsupported).toBe(true)
    expect(s.nativeModel.id).toBe('gemini-4-live')
    s.draft.voice = 'kore' // clássica vale em todos
    expect(s.voiceUnsupported).toBe(false)
    s.draft.voice = 'pt-br-advisor-10'
    s.draft.model = 'gemini-4-live'
    expect(s.voiceUnsupported).toBe(false)
  })
})

describe('áudio e limpar conversa', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    setAudio.mockReset()
    clearConversation.mockReset()
    await useSettingsStore().load()
  })

  it('setAudio grava o aparelho e mantém o anterior se falhar', async () => {
    const s = useSettingsStore()
    expect(s.applied.half_duplex).toBe('1') // padrão: ligado
    setAudio.mockResolvedValueOnce({ ok: false, error: 'aparelho ocupado' })
    expect(await s.setAudio({ mic_device: 'USB' })).toBe('aparelho ocupado')
    expect(s.applied.mic_device).toBe('')
    setAudio.mockResolvedValueOnce({ ok: true, inputs: ['USB'], outputs: [], missing: { mic: false, speaker: false } })
    expect(await s.setAudio({ mic_device: 'USB', half_duplex: false })).toBe('')
    expect(setAudio).toHaveBeenLastCalledWith({ mic_device: 'USB', half_duplex: '0' })
    expect(s.applied).toMatchObject({ mic_device: 'USB', half_duplex: '0' })
    expect(s.sources.mic_device).toBe('tela')
    expect(s.audio.inputs).toEqual(['USB'])
    expect(s.pendingOf('global')).toEqual([])
  })

  it('limpar conversa devolve erro ou aviso', async () => {
    const s = useSettingsStore()
    clearConversation.mockResolvedValueOnce({ ok: false, error: 'o assistente não está rodando' })
    expect(await s.clearConversation()).toEqual({ error: 'o assistente não está rodando' })
    clearConversation.mockResolvedValueOnce({ ok: true, warning: '' })
    expect(await s.clearConversation()).toEqual({ warning: '' })
  })
})
