import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

vi.mock('../src/bridge', () => ({
  api: {
    getSettings: async () => ({ values: { theme: 'dark', assistant_name: 'Elyder' }, online: true, key: { saved: true, vault: true } })
  }
}))

const { useSettingsStore } = await import('../src/Stores/settings')
globalThis.useSettingsStore = useSettingsStore // auto-import do Vite
globalThis.ref = ref
const { useSettingsNav } = await import('../src/composables/useSettingsNav')

describe('pergunta ao sair de um item com pendência', () => {
  let s, nav, applyResult
  beforeEach(async () => {
    setActivePinia(createPinia())
    s = useSettingsStore()
    await s.load()
    s.openSettings('global', 'theme')
    applyResult = true
    nav = useSettingsNav(async () => {
      if (applyResult) Object.assign(s.applied, { theme: s.draft.theme })
      return applyResult
    })
  })

  it('sem pendência troca direto; trocar de aba no mesmo item nunca pergunta', () => {
    s.draft.theme = 'light'
    nav.go('global', 'audio')
    expect([nav.guard.value, s.tabs.global]).toEqual([null, 'audio'])
    s.discard('global')
    nav.go('assistant')
    expect([nav.guard.value, s.page]).toEqual([null, 'assistant'])
  })

  it('continuar editando fica no item, com a mudança', () => {
    s.draft.theme = 'light'
    nav.go('assistant')
    expect(nav.guard.value).toEqual({ page: 'assistant', tab: 'identity' })
    nav.stay()
    expect([nav.guard.value, s.page, s.draft.theme]).toEqual([null, 'global', 'light'])
  })

  it('descartar perde a mudança e vai', () => {
    s.draft.theme = 'light'
    nav.go('assistant', 'voice')
    nav.discard()
    expect([s.page, s.tabs.assistant, s.draft.theme]).toEqual(['assistant', 'voice', 'dark'])
  })

  it('aplicar grava e vai; se falhar, fica no item', async () => {
    s.draft.theme = 'light'
    applyResult = false
    nav.go('assistant')
    await nav.applyAndGo()
    expect([nav.guard.value, s.page]).toEqual([null, 'global'])
    applyResult = true
    nav.go('assistant')
    await nav.applyAndGo()
    expect([s.page, s.applied.theme]).toEqual(['assistant', 'light'])
  })

  it('fechar com pendência pergunta; sem pendência fecha; Esc na pergunta continua editando', () => {
    const done = vi.fn()
    s.draft.theme = 'light'
    nav.requestClose(done)
    expect(nav.guard.value).toEqual({ close: true })
    nav.requestClose(done) // Esc com a pergunta aberta
    expect([nav.guard.value, done.mock.calls.length, s.open]).toEqual([null, 0, true])
    nav.requestClose(done)
    nav.discard()
    expect([s.open, s.draft.theme]).toEqual([false, 'dark'])
    s.open = true
    nav.requestClose(done)
    expect(done).toHaveBeenCalledOnce()
  })
})
