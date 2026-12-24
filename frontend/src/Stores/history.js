import { defineStore } from 'pinia'
import { api } from '../bridge'

export const LIST_STEP = 20

/**
 * Conversas antigas do Sofias Memory (Slice 12): só leitura, e apagar uma. Não toca na conversa
 * atual. O que está aqui some ao fechar o painel.
 */
export const useHistoryStore = defineStore('history', {
  state: () => ({
    open: false,
    /** loading | ready | error */
    status: 'loading',
    reason: '',
    /** [{ id, started, title?, total? }] — título e total chegam depois */
    items: [],
    shown: LIST_STEP,
    canDelete: false,
    deleting: '',
    /** null | { id, started, title, status, reason, messages, next, more } */
    reading: null
  }),

  getters: {
    visible: (state) => state.items.slice(0, state.shown),
    hasMore: (state) => state.items.length > state.shown
  },

  actions: {
    async show() {
      this.open = true
      await this.load()
    },

    close() {
      this.open = false
      this.reading = null
      this.items = []
    },

    async load() {
      Object.assign(this, { status: 'loading', reason: '', items: [], shown: LIST_STEP, reading: null })
      const r = await api.oldConversations()
      if (!this.open) return
      if (!r?.ok) return Object.assign(this, { status: 'error', reason: r?.reason || 'unavailable' })
      Object.assign(this, { status: 'ready', items: r.items, canDelete: !!r.can_delete })
      await this._titles()
    },

    async showMore() {
      this.shown += LIST_STEP
      await this._titles()
    },

    async _titles() {
      const ids = this.visible.filter((c) => c.total === undefined).map((c) => c.id)
      if (!ids.length) return
      const r = await api.oldConversationTitles(ids)
      for (const c of this.items) if (r?.items?.[c.id]) Object.assign(c, r.items[c.id])
    },

    async read(id) {
      const c = this.items.find((x) => x.id === id)
      if (!c) return
      this.reading = { id, started: c.started, title: c.title || '', status: 'loading', reason: '', messages: [], next: 0, more: false }
      await this.older()
    },

    /** Lê a página anterior e põe na frente. Se o usuário já saiu desta conversa, descarta. */
    async older() {
      const cur = this.reading
      if (!cur || cur.more) return
      cur.more = true
      cur.reason = ''
      const r = await api.readOldConversation(cur.id, cur.next)
      cur.more = false
      if (this.reading !== cur) return
      if (!r?.ok) {
        cur.reason = r?.reason || 'unavailable'
        if (!cur.messages.length) cur.status = 'error'
        if (cur.reason === 'gone') this._remove(cur.id)
        return
      }
      const have = new Set(cur.messages.map((m) => m.id))
      cur.messages = [...r.messages.filter((m) => !have.has(m.id)), ...cur.messages]
      cur.next = r.next
      cur.status = 'ready'
    },

    back() {
      this.reading = null
    },

    /** Devolve '' se apagou, ou o motivo. */
    async remove(id) {
      if (this.deleting) return ''
      this.deleting = id
      try {
        const r = await api.deleteOldConversation(id)
        if (!r?.ok) return r?.reason || 'unavailable'
        this._remove(id)
        await this._titles() // uma nova pode ter entrado na parte visível
        return ''
      } finally {
        this.deleting = ''
      }
    },

    _remove(id) {
      this.items = this.items.filter((c) => c.id !== id)
    }
  }
})
