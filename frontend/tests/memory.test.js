import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const KEY = 'sf-chave-de-teste-123'
let status
const memoryStatus = vi.fn(async () => ({ ...status }))
const saveMemoryConnection = vi.fn()
const removeMemoryConnection = vi.fn()
const setConversationSync = vi.fn()
const deleteServerConversations = vi.fn()
vi.mock('../src/bridge', () => ({
  api: {
    memoryStatus: () => memoryStatus(),
    saveMemoryConnection: (url, key) => saveMemoryConnection(url, key),
    removeMemoryConnection: () => removeMemoryConnection(),
    setConversationSync: (on) => setConversationSync(on),
    deleteServerConversations: () => deleteServerConversations()
  }
}))
vi.mock('element-plus', async (orig) => ({
  ...(await orig()),
  ElMessageBox: { confirm: vi.fn(async () => 'confirm') }
}))

const { ElMessageBox } = await import('element-plus')
const { useMemoryStore } = await import('../src/Stores/memory')
const { useSettingsStore, PAGE_TABS } = await import('../src/Stores/settings')
const { i18n } = await import('../src/locales/i18n')
const MemorySettings = (await import('../src/Components/Settings/MemorySettings.vue')).default

const ConversationSync = (await import('../src/Components/Settings/ConversationSync.vue')).default

const mountConversation = async () => {
  const w = mount(ConversationSync, { global: { plugins: [i18n] } })
  await flushPromises()
  return w
}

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

  it('Conexões cuida só do servidor: as opções da conversa ficam no Assistente', async () => {
    const w = await mountTab()
    expect(w.find('.conversation').exists()).toBe(false)
    expect(Object.keys(PAGE_TABS.assistant)).toContain('conversation')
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

describe('Conversa no Sofias Memory (Slice 09)', () => {
  const CONV = { enabled: false, available: true, checked: true, supported: true, can_delete: true, pending: 0, paused: '' }
  const connected = (conversation) => ({ configured: true, url: 'https://m.exemplo.com', key_saved: true, state: 'ok', conversation: { ...CONV, ...conversation } })
  const sw = (w) => w.find('.conversation .el-switch')

  beforeEach(() => {
    setActivePinia(createPinia())
    setConversationSync.mockReset()
    deleteServerConversations.mockReset()
    ElMessageBox.confirm.mockClear()
  })

  it('sem conexão, a chave fica desligada e sem o botão de apagar', async () => {
    status = { configured: false, url: '', key_saved: false, state: 'not_configured', conversation: { ...CONV, available: false } }
    const w = await mountConversation()
    expect(sw(w).classes()).toContain('is-disabled')
    expect(w.find('.conversation .note').text()).toContain('configure antes a conexão')
    await w.find('.conversation .link').trigger('click')
    expect(w.emitted('navigate')).toEqual([['connections', 'memory']])
    expect(w.find('.conversation button.danger').exists()).toBe(false)
  })

  it('ligar pede confirmação antes; cancelar não liga', async () => {
    status = connected()
    const w = await mountConversation()
    ElMessageBox.confirm.mockRejectedValueOnce('cancel')
    await sw(w).trigger('click')
    await flushPromises()
    expect(ElMessageBox.confirm).toHaveBeenCalledTimes(1)
    expect(setConversationSync).not.toHaveBeenCalled()
    setConversationSync.mockResolvedValueOnce({ ok: true, ...connected({ enabled: true, pending: 3 }).conversation })
    await sw(w).trigger('click')
    await flushPromises()
    expect(setConversationSync).toHaveBeenCalledWith(true)
    expect(w.find('.conversation .note').text()).toBe('3 mensagens aguardando envio.')
  })

  it('servidor sem contrato: avisa e não liga', async () => {
    status = connected({ supported: false, can_delete: false })
    const w = await mountConversation()
    expect(w.find('.conversation .note').text()).toContain('contrato de Sessions')
    expect(w.find('.conversation button.danger').exists()).toBe(false)
  })

  it('desligar não pede confirmação e mostra a contagem zerada', async () => {
    status = connected({ enabled: true, pending: 1 })
    const w = await mountConversation()
    expect(w.find('.conversation .note').text()).toBe('1 mensagem aguardando envio.')
    setConversationSync.mockResolvedValueOnce({ ok: true, ...CONV })
    await sw(w).trigger('click')
    await flushPromises()
    expect(ElMessageBox.confirm).not.toHaveBeenCalled()
    expect(setConversationSync).toHaveBeenCalledWith(false)
  })

  it('apagar só aparece com sessions.delete e pede confirmação', async () => {
    status = connected({ enabled: true })
    const w = await mountConversation()
    deleteServerConversations.mockResolvedValueOnce({ ok: true, deleted: 2, failed: 0, ...CONV })
    await w.find('.conversation button.danger').trigger('click')
    await flushPromises()
    expect(ElMessageBox.confirm).toHaveBeenCalledTimes(1)
    expect(deleteServerConversations).toHaveBeenCalled()
    expect(useMemoryStore().conversation.enabled).toBe(false)
  })
})
