/**
 * Ponte com o Python (pywebview).
 *
 * Python → UI: o backend chama `window.hud.*` (mesma API do HUD antigo) e aqui tudo vira
 * estado no store. UI → Python: `api.*` chama `window.pywebview.api.*`; fora do app,
 * cai no modo demonstração.
 */
import { useToast } from './composables/useToast'
import { useChatStore } from './Stores/chat'

let store = null

const noop = () => {}

export function installBridge(pinia) {
  store = useChatStore(pinia)

  window.hud = {
    setState: (s) => store.setVoice(s),
    setLevel: (v) => store.setLevel(v),
    chat: (id, role, text, final = true, via = '') => store.upsert(id, role, text, final, via),
    setHistory: (turns) => store.setHistory(turns),
    setConnection: (state, detail) => store.setConnection(state, detail),
    notify: (type, text, title) => useToast().notify({ type, text, title }),
    // HUD orbital: memórias não são desenhadas nesta interface (Slice 03)
    transcript: noop,
    setMemories: noop,
    focus: noop,
    recall: noop,
    addEdge: noop,
    dimRecall: noop,
    clearRecall: noop
  }

  const connect = () => {
    store.appMode = true
    window.pywebview.api.ready()
  }
  if (window.pywebview?.api) connect()
  else window.addEventListener('pywebviewready', connect, { once: true })
}

export const api = {
  toggleMic() {
    if (store.appMode) return window.pywebview.api.toggle_mic()
    demo.toggleMic()
  },
  sendText(text) {
    if (store.appMode) return window.pywebview.api.send_text(text)
    demo.sendText(text)
  }
}

/** Modo demonstração (navegador, sem Python): simula um turno para desenvolver a UI. */
const demo = {
  timer: null,
  toggleMic() {
    store.micOn = !store.micOn
    store.setVoice(store.micOn ? 'listening' : 'idle')
  },
  sendText(text) {
    const id = `demo${Date.now()}`
    store.upsert(`${id}-u`, 'user', text, true, 'text')
    store.setVoice('thinking')
    clearTimeout(demo.timer)
    demo.timer = setTimeout(() => {
      store.setVoice('speaking')
      const answer = 'Modo demonstração: no app, a resposta do Elyder aparece aqui e é falada.'
      let i = 0
      const tick = setInterval(() => {
        i += 3
        store.upsert(`${id}-a`, 'assistant', answer.slice(0, i), i >= answer.length, 'text')
        store.setLevel(0.3 + Math.random() * 0.5)
        if (i >= answer.length) {
          clearInterval(tick)
          store.setLevel(0)
          store.setVoice(store.micOn ? 'listening' : 'idle')
        }
      }, 30)
    }, 700)
  }
}
