import { defineStore } from 'pinia'
import { api } from '../bridge'

/**
 * Memórias na tela (Slice 11): o que a busca trouxe para cada resposta e o cartão "Apagar este
 * fato?". Só vive enquanto o app está aberto. "Consultadas", e não "usadas": o app sabe o que a
 * busca trouxe, não o que o modelo aproveitou.
 */
export const useFactsStore = defineStore('facts', {
  state: () => ({
    /** { [id da mensagem]: [{ id, text }] } */
    recalls: {},
    /** null | { id, text, state: waiting|deleting|deleted|gone|failed|unknown, reason } */
    card: null
  }),

  actions: {
    /** Várias buscas na mesma resposta se somam, sem repetir fatos. */
    addRecall(msgId, facts) {
      const list = this.recalls[msgId] || []
      const fresh = (facts || []).filter((f, i, all) => !list.some((x) => x.id === f.id) && all.findIndex((x) => x.id === f.id) === i)
      if (fresh.length) this.recalls[msgId] = [...list, ...fresh]
    },

    /** Apagado ou corrigido, por qualquer caminho: some de todas as listas. */
    gone(id) {
      for (const [msgId, list] of Object.entries(this.recalls)) this.recalls[msgId] = list.filter((f) => f.id !== id)
    },

    reset() {
      this.recalls = {}
    },

    setCard(card) {
      this.card = card || null
    },

    /** Apagar (true), ou cancelar/fechar (false). Devolve false se o pedido já tinha acabado. */
    async answer(del) {
      const card = this.card
      if (!card || card.state === 'deleting') return true
      if (del) this.card = { ...card, state: 'deleting' }
      const r = await api.answerForget(card.id, del)
      if (r?.ok) return true
      if (this.card?.id === card.id) this.card = null
      return !del
    },

    /** "Esquecer" na lista. Devolve { state, reason }. */
    async forget(id) {
      const r = await api.forgetFact(id)
      return { state: r?.state || 'failed', reason: r?.reason || '' }
    }
  }
})
