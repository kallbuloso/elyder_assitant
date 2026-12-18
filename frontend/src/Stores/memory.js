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
    loaded: false
  }),

  actions: {
    _set(r) {
      if (!r) return
      if ('configured' in r) this.configured = !!r.configured
      if ('url' in r) this.url = r.url || ''
      if ('key_saved' in r) this.keySaved = !!r.key_saved
      if ('state' in r) this.state = r.state || 'not_configured'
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
