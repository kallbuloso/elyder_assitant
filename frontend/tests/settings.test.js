import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const apply = vi.fn()
vi.mock('../src/bridge', () => ({
  api: {
    getSettings: async () => ({
      values: { language: 'pt-BR', theme: 'dark', assistant_name: 'Elyder', user_name: '', voice: 'kore', model: 'gemini-3.8-live' },
      sources: { assistant_name: '.env' },
      online: true
    }),
    saveSettings: async () => ({ ok: true }),
    apply: (patch) => apply(patch)
  }
}))

const { filterVoices, useSettingsStore, voiceFits, voiceLanguage } = await import('../src/Stores/settings')
const { i18n } = await import('../src/locales/i18n')

describe('settings store', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    apply.mockReset()
    await useSettingsStore().load()
  })

  it('só idioma, nomes, voz e modelo ficam pendentes; tema não', async () => {
    const s = useSettingsStore()
    await s.setTheme('light')
    expect(s.pending).toEqual([])
    s.draft.assistant_name = 'Sofia'
    s.draft.voice = 'pt-br-advisor-1'
    expect(s.pending).toEqual(['assistant_name', 'voice'])
    expect(s.displayName).toBe('Sofia')
  })

  it('idioma aplica na hora: tela e conversa; se falhar, a tela volta', async () => {
    const s = useSettingsStore()
    s.loadVoices = () => {}
    apply.mockResolvedValueOnce({ ok: false, error: 'sem conexão' })
    expect(await s.setLanguage('en')).toBe('sem conexão')
    expect(i18n.global.locale.value).toBe('pt_BR')
    expect(s.applied.language).toBe('pt-BR')

    apply.mockResolvedValueOnce({ ok: true })
    expect(await s.setLanguage('en')).toBe('')
    expect(apply).toHaveBeenLastCalledWith({ language: 'en' })
    expect(i18n.global.locale.value).toBe('en')
    expect(s.applied.language).toBe('en')
    expect(s.pending).toEqual([]) // não depende do Aplicar do painel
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
})
