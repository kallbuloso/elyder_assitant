import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const KEY = 'sf-chave-de-teste-123'
let status
const memoryStatus = vi.fn(async () => ({ ...status }))
const saveMemoryConnection = vi.fn()
const removeMemoryConnection = vi.fn()
vi.mock('../src/bridge', () => ({
  api: {
    memoryStatus: () => memoryStatus(),
    saveMemoryConnection: (url, key) => saveMemoryConnection(url, key),
    removeMemoryConnection: () => removeMemoryConnection()
  }
}))
vi.mock('element-plus', async (orig) => ({
  ...(await orig()),
  ElMessageBox: { confirm: vi.fn(async () => 'confirm') }
}))

const { useMemoryStore } = await import('../src/Stores/memory')
const { useSettingsStore, PAGE_TABS } = await import('../src/Stores/settings')
const { i18n } = await import('../src/locales/i18n')
const MemorySettings = (await import('../src/Components/Settings/MemorySettings.vue')).default

const mountTab = async () => {
  const w = mount(MemorySettings, { global: { plugins: [i18n] } })
  await flushPromises()
  return w
}

describe('Sofias Memory', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    status = { configured: false, url: '', key_saved: false, state: 'not_configured' }
    saveMemoryConnection.mockReset()
    removeMemoryConnection.mockReset()
  })

  it('Conexões não tem pendência nem Desfazer/Aplicar', () => {
    const s = useSettingsStore()
    expect(Object.keys(PAGE_TABS.connections)).toEqual(['memory'])
    expect(s.pendingOf('connections')).toEqual([])
    expect(s.tabPending('connections', 'memory')).toBe(false)
  })

  it('mostra o estado e nunca preenche o campo da chave', async () => {
    status = { configured: true, url: 'https://m.exemplo.com', key_saved: true, state: 'unavailable' }
    const w = await mountTab()
    expect(w.find('.status').text()).toBe('Fora do ar')
    const inputs = w.findAll('input')
    expect(inputs[0].element.value).toBe('https://m.exemplo.com')
    expect(inputs[1].element.value).toBe('')
    expect(inputs[1].attributes('type')).toBe('password')
    expect(inputs[1].attributes('placeholder')).toContain('Cofre')
  })

  it('testar e salvar: erro com motivo próprio, sucesso limpa a chave', async () => {
    const w = await mountTab()
    const [url, key] = w.findAll('input')
    await url.setValue('https://m.exemplo.com')
    await key.setValue(KEY)
    saveMemoryConnection.mockResolvedValueOnce({ ok: false, reason: 'rejected', error: 'texto do python' })
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(saveMemoryConnection).toHaveBeenCalledWith('https://m.exemplo.com', KEY)
    expect(w.find('.error').text()).toBe('A chave foi recusada pelo Sofias Memory.')
    saveMemoryConnection.mockResolvedValueOnce({ ok: true, warning: '', configured: true, url: 'https://m.exemplo.com', key_saved: true, state: 'ok' })
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(w.findAll('input')[1].element.value).toBe('')
    expect(w.find('.status').text()).toBe('Conectado')
    expect(JSON.stringify(useMemoryStore().$state)).not.toContain(KEY)
  })

  it('sem chave nova, usa a salva (manda null)', async () => {
    status = { configured: true, url: 'https://m.exemplo.com', key_saved: true, state: 'ok' }
    const w = await mountTab()
    saveMemoryConnection.mockResolvedValueOnce({ ok: true, ...status })
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(saveMemoryConnection).toHaveBeenCalledWith('https://m.exemplo.com', null)
  })

  it('remover volta para não configurado', async () => {
    status = { configured: true, url: 'https://m.exemplo.com', key_saved: true, state: 'ok' }
    const w = await mountTab()
    removeMemoryConnection.mockResolvedValueOnce({ ok: true, configured: false, url: '', key_saved: false, state: 'not_configured' })
    await w.find('button.danger').trigger('click')
    await flushPromises()
    expect(removeMemoryConnection).toHaveBeenCalled()
    expect(w.find('.status').text()).toBe('Não configurado')
    expect(w.findAll('input')[0].element.value).toBe('')
  })
})
