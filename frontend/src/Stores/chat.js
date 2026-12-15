import { defineStore } from 'pinia'

/** Chave do dia local (AAAA-MM-DD) de um timestamp ISO; vazio se inválido. */
export function dayKey(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 'today' | 'yesterday' | data por extenso curta, relativo a `now`. */
export function dayLabel(key, now = new Date()) {
  const today = dayKey(now.toISOString())
  const y = new Date(now)
  y.setDate(y.getDate() - 1)
  if (key === today) return 'today'
  if (key === dayKey(y.toISOString())) return 'yesterday'
  const [yy, mm, dd] = key.split('-').map(Number)
  return new Date(yy, mm - 1, dd).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: yy === now.getFullYear() ? undefined : 'numeric' })
}

let seq = 0

export const useChatStore = defineStore('chat', {
  state: () => ({
    /** [{ id, role: 'user'|'assistant', text, final, ts, via }] */
    messages: [],
    /** idle | listening | thinking | speaking */
    voice: 'idle',
    /** connecting | connected | reconnecting | error */
    connection: 'connecting',
    connectionDetail: '',
    micOn: false,
    level: 0,
    /** true dentro do pywebview; fora dele a UI roda em modo demonstração */
    appMode: false
  }),

  getters: {
    /** Mensagens com separadores de dia: [{ type: 'day', key } | { type: 'msg', msg }] */
    timeline(state) {
      const out = []
      let last = null
      for (const msg of state.messages) {
        const key = dayKey(msg.ts)
        if (key && key !== last) {
          out.push({ type: 'day', key })
          last = key
        }
        out.push({ type: 'msg', msg })
      }
      return out
    },
    thinking: (state) => state.voice === 'thinking',
    blocked: (state) => state.connection === 'error'
  },

  actions: {
    setHistory(turns) {
      this.messages = (turns || []).map((t) => ({
        id: `h${seq++}`,
        role: t.role,
        text: t.text,
        final: true,
        ts: t.ts || '',
        via: t.via || ''
      }))
    },

    /** Mesmo id = mesma mensagem: parciais chegam e depois a final, sem duplicar. */
    upsert(id, role, text, final = true, via = '') {
      if (!text) return
      const msg = this.messages.find((m) => m.id === id)
      if (msg) {
        msg.text = text
        msg.final = final
        if (via) msg.via = via
        if (final && !msg.ts) msg.ts = new Date().toISOString()
        return
      }
      this.messages.push({ id, role, text, final, ts: new Date().toISOString(), via })
    },

    setVoice(state) {
      if (['idle', 'listening', 'thinking', 'speaking'].includes(state)) this.voice = state
    },

    /** O backend avisa quando o microfone liga ou desliga; o estado de voz não diz isso. */
    setMic(on) {
      this.micOn = !!on
    },

    setConnection(state, detail = '') {
      this.connection = state
      this.connectionDetail = detail || ''
    },

    setLevel(v) {
      this.level = Math.max(0, Math.min(1, Number(v) || 0))
    }
  }
})
