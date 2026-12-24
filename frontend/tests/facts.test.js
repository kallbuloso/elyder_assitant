import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installBridge } from '../src/bridge'
import ForgetCard from '../src/Components/ForgetCard.vue'
import RecalledFacts from '../src/Components/RecalledFacts.vue'
import { i18n } from '../src/locales/i18n'
import { useFactsStore } from '../src/Stores/facts'

const COFFEE = { id: 'm1', text: 'O usuário prefere café sem açúcar.' }
const TEA = { id: 'm2', text: 'O usuário toma chá à noite.' }
const flush = () => new Promise((r) => setTimeout(r))

let pinia, py, facts
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  i18n.global.locale.value = 'pt-BR'
  py = {
    ready: vi.fn(),
    get_settings: vi.fn(async () => ({ values: {}, sources: {}, online: true, key: { saved: true, vault: true } })),
    answer_forget: vi.fn(async () => ({ ok: true })),
    forget_fact: vi.fn(async () => ({ ok: true, state: 'deleted', reason: '' }))
  }
  window.pywebview = { api: py }
  installBridge(pinia)
  facts = useFactsStore()
})
let w
afterEach(() => {
  w?.unmount()
  delete window.pywebview
})
const show = (component, props) => (w = mount(component, { props, global: { plugins: [pinia, i18n] }, attachTo: document.body }))
const button = (text) => w.findAll('button').find((b) => b.text() === text)

describe('memórias consultadas', () => {
  it('buscas da mesma resposta se somam sem repetir, e fato apagado some de todas as listas', () => {
    window.hud.addRecall('t1-assistant', [COFFEE, COFFEE])
    window.hud.addRecall('t1-assistant', [COFFEE, TEA])
    window.hud.addRecall('t2-assistant', [COFFEE])
    expect(facts.recalls['t1-assistant']).toEqual([COFFEE, TEA])
    window.hud.factGone('m1')
    expect(facts.recalls).toEqual({ 't1-assistant': [TEA], 't2-assistant': [] })
    window.hud.setHistory([])
    expect(facts.recalls).toEqual({})
  })

  it('começa recolhida, com a contagem certa; sem fatos, a linha não existe', async () => {
    show(RecalledFacts, { msgId: 't1-assistant' })
    expect(w.find('button').exists()).toBe(false)
    window.hud.addRecall('t1-assistant', [COFFEE])
    await flush()
    const toggle = w.find('.toggle')
    expect(toggle.text()).toBe('1 memória consultada')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(w.find('ul').isVisible()).toBe(false)
    window.hud.addRecall('t1-assistant', [TEA])
    await toggle.trigger('click')
    expect(toggle.text()).toBe('2 memórias consultadas')
    expect(w.find('ul').isVisible()).toBe(true)
    expect(w.find('.text').text()).toBe(COFFEE.text)
  })

  it('Esquecer só apaga no segundo clique, e o foco vai para Cancelar', async () => {
    window.hud.addRecall('t1-assistant', [COFFEE, TEA])
    show(RecalledFacts, { msgId: 't1-assistant' })
    await w.find('.toggle').trigger('click')
    await button('Esquecer').trigger('click')
    await flush()
    expect(py.forget_fact).not.toHaveBeenCalled()
    expect(document.activeElement.textContent.trim()).toBe('Cancelar')
    await button('Cancelar').trigger('click')
    expect(button('Apagar')).toBeUndefined()
    await button('Esquecer').trigger('click')
    await button('Apagar').trigger('click')
    expect(py.forget_fact.mock.calls).toEqual([['m1']])
  })

  it('falha mantém o fato na lista', async () => {
    py.forget_fact.mockResolvedValue({ ok: true, state: 'failed', reason: 'unavailable' })
    window.hud.addRecall('t1-assistant', [COFFEE])
    show(RecalledFacts, { msgId: 't1-assistant' })
    await w.find('.toggle').trigger('click')
    await button('Esquecer').trigger('click')
    await button('Apagar').trigger('click')
    await flush()
    expect(w.find('.text').text()).toBe(COFFEE.text)
    expect(button('Esquecer')).toBeDefined()
    expect(document.body.textContent).toContain('O fato não foi apagado')
  })
})

it('avisa quando o assistente disse que guardou e não guardou', async () => {
  window.hud.notSaved()
  await flush()
  expect(document.body.textContent).toContain('Nada foi guardado na memória')
})

describe('cartão de apagar', () => {
  const card = (state, extra = {}) => window.hud.setForgetCard({ ...COFFEE, id: 'c1', state, reason: '', ...extra })

  it('mostra o texto exato e manda a resposta com o id do cartão', async () => {
    card('waiting')
    show(ForgetCard)
    expect(w.find('.fact').text()).toBe(COFFEE.text)
    await button('Apagar').trigger('click')
    expect(py.answer_forget.mock.calls).toEqual([['c1', true]])
    expect(facts.card.state).toBe('deleting')
    await facts.answer(true) // segundo clique enquanto apaga
    expect(py.answer_forget).toHaveBeenCalledTimes(1)
  })

  it('Cancelar não apaga', async () => {
    card('waiting')
    show(ForgetCard)
    await button('Cancelar').trigger('click')
    expect(py.answer_forget.mock.calls).toEqual([['c1', false]])
  })

  it.each([
    ['deleted', '', 'Fato apagado da memória', 'A conversa ainda contém o assunto'],
    ['gone', '', 'já não estava na memória', ''],
    ['failed', 'unavailable', 'não foi apagado', 'fora do ar'],
    ['failed', 'motivo_novo', 'não foi apagado', 'continua na memória'],
    ['unknown', 'unavailable', 'Não sei se', 'não respondeu a tempo']
  ])('estado %s %s', (state, reason, title, note) => {
    card(state, { reason })
    show(ForgetCard)
    expect(w.text()).toContain(title)
    expect(w.text()).toContain(note)
    expect(button('Apagar')).toBeUndefined()
    expect(button('Fechar')).toBeDefined()
  })

  it('cartão vencido fecha e avisa', async () => {
    py.answer_forget.mockResolvedValue({ ok: false, reason: 'expired' })
    card('waiting')
    show(ForgetCard)
    await button('Apagar').trigger('click')
    await flush()
    expect(facts.card).toBe(null)
    expect(document.body.textContent).toContain('Este pedido já foi encerrado')
  })

  it('o Python fecha o cartão com null', () => {
    card('waiting')
    window.hud.setForgetCard(null)
    expect(facts.card).toBe(null)
  })
})
