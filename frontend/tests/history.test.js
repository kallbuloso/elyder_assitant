import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installBridge } from '../src/bridge'
import HistoryList from '../src/Components/History/HistoryList.vue'
import HistoryReader from '../src/Components/History/HistoryReader.vue'
import { i18n } from '../src/locales/i18n'
import { useChatStore } from '../src/Stores/chat'
import { useHistoryStore } from '../src/Stores/history'

const flush = () => new Promise((r) => setTimeout(r))
const list = (n) => Array.from({ length: n }, (_, i) => ({ id: `c${i}`, started: '2026-12-20T10:00:00' }))
const msgs = (from, to) =>
  Array.from({ length: to - from }, (_, i) => ({ id: `m${from + i}`, role: i % 2 ? 'assistant' : 'user', text: `texto ${from + i}`, ts: '2026-12-20T10:00:00', via: '' }))

let pinia, py, history, w
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  i18n.global.locale.value = 'pt-BR'
  py = {
    ready: vi.fn(),
    get_settings: vi.fn(async () => ({ values: {}, sources: {}, online: true, key: { saved: true, vault: true } })),
    old_conversations: vi.fn(async () => ({ ok: true, can_delete: true, items: list(25) })),
    old_conversation_titles: vi.fn(async (ids) => ({ ok: true, items: Object.fromEntries(ids.map((i) => [i, { title: `título ${i}`, total: 2 }])) })),
    read_old_conversation: vi.fn(async (id, offset) =>
      offset ? { ok: true, total: 150, next: null, messages: msgs(0, 51) } : { ok: true, total: 150, next: 100, messages: msgs(50, 150) }
    ),
    delete_old_conversation: vi.fn(async () => ({ ok: true }))
  }
  window.pywebview = { api: py }
  installBridge(pinia)
  history = useHistoryStore()
})
afterEach(() => {
  w?.unmount()
  delete window.pywebview
})
const show = (component) => (w = mount(component, { global: { plugins: [pinia, i18n] }, attachTo: document.body }))
const button = (text) => w.findAll('button').find((b) => b.text() === text)

describe('lista', () => {
  it('mostra 20 por vez e só pede os títulos que faltam', async () => {
    await history.show()
    show(HistoryList)
    expect(w.findAll('li')).toHaveLength(20)
    expect(w.find('.title').text()).toBe('título c0')
    expect(w.find('.meta').text()).toContain('2 mensagens')
    await button('Mostrar mais').trigger('click')
    await flush()
    expect(w.findAll('li')).toHaveLength(25)
    expect(py.old_conversation_titles.mock.calls.map((c) => c[0].length)).toEqual([20, 5])
    expect(button('Mostrar mais')).toBeUndefined()
  })

  it.each([
    ['unavailable', 'fora do ar', 'Tentar de novo'],
    ['not_configured', 'configure a conexão', 'Abrir Conexões'],
    ['unsupported', 'Atualize o servidor', 'Tentar de novo']
  ])('falha %s nunca parece lista vazia', async (reason, text, action) => {
    py.old_conversations.mockResolvedValue({ ok: false, reason })
    await history.show()
    show(HistoryList)
    expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('Nenhuma conversa')
    expect(button(action)).toBeDefined()
  })

  it('vazia, conversa sem mensagens e sem título', async () => {
    py.old_conversations.mockResolvedValue({ ok: true, can_delete: false, items: [] })
    await history.show()
    show(HistoryList)
    expect(w.text()).toContain('Nenhuma conversa antiga')
    py.old_conversations.mockResolvedValue({ ok: true, can_delete: false, items: list(2) })
    py.old_conversation_titles.mockResolvedValue({ ok: true, items: { c0: { title: '', total: 0 } } })
    await history.load()
    await flush()
    expect(w.findAll('.title').map((x) => x.text())).toEqual(['Conversa vazia', 'Conversa'])
    expect(button('Apagar')).toBeUndefined() // o servidor não permite apagar
  })

  it('apagar exige o segundo clique e tira só aquela', async () => {
    await history.show()
    show(HistoryList)
    await button('Apagar').trigger('click')
    await flush()
    expect(py.delete_old_conversation).not.toHaveBeenCalled()
    expect(document.activeElement.textContent.trim()).toBe('Cancelar')
    await button('Cancelar').trigger('click')
    await button('Apagar').trigger('click')
    await button('Apagar para sempre').trigger('click')
    await flush()
    expect(py.delete_old_conversation.mock.calls).toEqual([['c0']])
    expect(history.items.map((c) => c.id)).toEqual(
      list(25)
        .map((c) => c.id)
        .slice(1)
    )
  })

  it.each([
    ['unavailable', 'A conversa não foi apagada'],
    ['unknown', 'Não sei se a conversa foi apagada']
  ])('falha %s ao apagar mantém a conversa e avisa', async (reason, text) => {
    py.delete_old_conversation.mockResolvedValue({ ok: false, reason })
    await history.show()
    show(HistoryList)
    await button('Apagar').trigger('click')
    await button('Apagar para sempre').trigger('click')
    await flush()
    expect(history.items).toHaveLength(25)
    expect(w.find('[role=alert]').text()).toContain(text)
  })
})

describe('leitura', () => {
  it('mostra as anteriores na frente, sem repetir, e não toca na conversa atual', async () => {
    const chat = useChatStore()
    chat.upsert('t1-user', 'user', 'atual')
    await history.show()
    await history.read('c0')
    show(HistoryReader)
    expect(w.findAll('article')).toHaveLength(100)
    await button('Mostrar anteriores').trigger('click')
    await flush()
    expect(w.findAll('article p').map((p) => p.text())).toEqual(msgs(0, 150).map((m) => m.text))
    expect(button('Mostrar anteriores')).toBeUndefined()
    expect(w.find('textarea, input').exists()).toBe(false)
    expect(chat.messages.map((m) => m.text)).toEqual(['atual'])
  })

  it('texto do servidor nunca vira HTML', async () => {
    py.read_old_conversation.mockResolvedValue({ ok: true, total: 1, next: null, messages: [{ ...msgs(0, 1)[0], text: '<img src=x>' }] })
    await history.show()
    await history.read('c0')
    show(HistoryReader)
    expect(w.find('article img').exists()).toBe(false)
    expect(w.find('article p').text()).toBe('<img src=x>')
  })

  it('resposta atrasada de outra conversa é descartada', async () => {
    await history.show()
    let late
    py.read_old_conversation.mockImplementationOnce(() => new Promise((r) => (late = r)))
    const first = history.read('c0')
    await history.read('c1')
    late({ ok: true, total: 1, next: null, messages: msgs(900, 901) })
    await first
    expect(history.reading.id).toBe('c1')
    expect(history.reading.messages).toHaveLength(100)
  })

  it('falha ao ler permite tentar de novo; apagada por fora sai da lista', async () => {
    await history.show()
    py.read_old_conversation.mockResolvedValueOnce({ ok: false, reason: 'unavailable' })
    await history.read('c0')
    show(HistoryReader)
    await button('Tentar de novo').trigger('click')
    await flush()
    expect(w.findAll('article')).toHaveLength(100)
    py.read_old_conversation.mockResolvedValueOnce({ ok: false, reason: 'gone' })
    await history.read('c1')
    expect(w.text()).toContain('não existe mais')
    expect(history.items.some((c) => c.id === 'c1')).toBe(false)
  })

  it('fechar o painel esquece tudo', async () => {
    await history.show()
    await history.read('c0')
    history.close()
    expect([history.open, history.items, history.reading]).toEqual([false, [], null])
  })
})
