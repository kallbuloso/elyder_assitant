import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { dayKey, dayLabel, useChatStore } from '../src/Stores/chat'

describe('chat store', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('parcial vira final na mesma mensagem, sem duplicar', () => {
    const chat = useChatStore()
    chat.upsert('t1-assistant', 'assistant', 'Seu projeto', false, 'voice')
    chat.upsert('t1-assistant', 'assistant', 'Seu projeto é o Atlas.', true, 'voice')
    expect(chat.messages).toHaveLength(1)
    expect(chat.messages[0]).toMatchObject({ text: 'Seu projeto é o Atlas.', final: true, via: 'voice' })
  })

  it('ignora texto vazio', () => {
    const chat = useChatStore()
    chat.upsert('x', 'user', '', true)
    expect(chat.messages).toHaveLength(0)
  })

  it('setHistory substitui a lista e agrupa por dia', () => {
    const chat = useChatStore()
    chat.upsert('antiga', 'user', 'some', true)
    chat.setHistory([
      { role: 'user', text: 'a', ts: '2026-12-13T10:00:00' },
      { role: 'assistant', text: 'b', ts: '2026-12-13T10:01:00', via: 'voice' },
      { role: 'user', text: 'c', ts: '2026-12-14T09:00:00' }
    ])
    expect(chat.messages.map((m) => m.text)).toEqual(['a', 'b', 'c'])
    expect(chat.timeline.map((i) => (i.type === 'day' ? `#${i.key}` : i.msg.text))).toEqual(['#2026-12-13', 'a', 'b', '#2026-12-14', 'c'])
  })

  it('turno antigo sem ts não quebra a linha do tempo', () => {
    const chat = useChatStore()
    chat.setHistory([{ role: 'user', text: 'sem data' }])
    expect(chat.timeline).toEqual([{ type: 'msg', msg: chat.messages[0] }])
  })
})

describe('dias', () => {
  const now = new Date(2026, 11, 14, 12, 0)
  it('Hoje, Ontem e data', () => {
    expect(dayLabel('2026-12-14', now)).toBe('today')
    expect(dayLabel('2026-12-13', now)).toBe('yesterday')
    expect(dayLabel('2026-12-01', now)).toMatch(/01/)
    expect(dayLabel('2025-12-01', now)).toMatch(/2025/)
  })
  it('ícone do microfone segue o backend, não o estado de voz', () => {
    const c = useChatStore()
    c.setMic(true)
    c.setVoice('listening')
    c.setVoice('idle')
    expect(c.micOn).toBe(true) // ouvir e parar de falar não desliga o mic
    c.setMic(false)
    c.setVoice('speaking')
    expect(c.micOn).toBe(false)
  })

  it('dayKey usa o dia local', () => {
    expect(dayKey('2026-12-14T23:30:00')).toBe('2026-12-14')
    expect(dayKey('não é data')).toBe('')
  })
})
