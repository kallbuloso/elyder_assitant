import { defineStore } from 'pinia'
import { api } from '../bridge'

/**
 * Sofias Memory (Slice 08): estado da conexão. A chave nunca chega aqui: o Python só diz se
 * há uma salva (`keySaved`). `state`: ok | unavailable | rejected | unsupported | not_configured.
 */
export const useMemoryStore = defineStore('memory', {
  state: () => ({
    configured: false,
    url: '',
    keySaved: false,
    state: 'not_configured',
    saving: false,
    loaded: false,
    // Slice 09: a conversa como Session. `paused`: '' | 'archived' | 'unsupported'
    conversation: { enabled: false, available: false, checked: false, supported: false, can_delete: false, pending: 0, paused: '' },
    switching: false,
    deleting: false
  }),

  actions: {
    _set(r) {
      if (!r) return
      if ('configured' in r) this.configured = !!r.configured
      if ('url' in r) this.url = r.url || ''
      if ('key_saved' in r) this.keySaved = !!r.key_saved
      if ('state' in r) this.state = r.state || 'not_configured'
      if (r.conversation) this.setConversation(r.conversation)
    },

    setConversation(c) {
      if (c) this.conversation = { ...this.conversation, ...c }
    },

    /** Liga ou desliga o envio da conversa. Devolve { reason } quando não deu. */
    async switchConversation(on) {
      if (this.switching) return { busy: true }
      this.switching = true
      try {
        const r = await api.setConversationSync(on)
        this._set(r)
        this.setConversation(r)
        return r?.ok ? {} : { reason: r?.reason || 'unavailable' }
      } finally {
        this.switching = false
      }
    },

    /** Apaga de verdade as conversas do Elyder no servidor. Devolve { deleted, failed, reason }. */
    async deleteServerConversations() {
      if (this.deleting) return { busy: true }
      this.deleting = true
      try {
        const r = await api.deleteServerConversations()
        this.setConversation(r)
        return { ok: !!r?.ok, deleted: r?.deleted || 0, failed: r?.failed || 0, reason: r?.reason || '' }
      } finally {
        this.deleting = false
      }
    },

    async load() {
      this._set(await api.memoryStatus())
      this.loaded = true
    },

    /** Testa e salva. Sem `key`, usa a chave já salva. Devolve { error, reason }, { warning }
     *  ou { busy: true } se já houver um teste em andamento. */
    async save(url, key = '') {
      if (this.saving) return { busy: true }
      this.saving = true
      try {
        const r = await api.saveMemoryConnection(url, key || null)
        if (!r?.ok) return { error: r?.error || 'erro desconhecido', reason: r?.reason || '' }
        this._set(r)
        return { warning: r.warning || '' }
      } finally {
        this.saving = false
      }
    },

    async remove() {
      const r = await api.removeMemoryConnection()
      if (!r?.ok) return r?.error || 'erro desconhecido'
      this._set(r)
      return ''
    },

    /** Mudança vinda do Python (fora do ar, voltou…). Devolve o estado anterior. */
    setState(state) {
      const before = this.state
      this.state = state
      return before
    }
  }
})
