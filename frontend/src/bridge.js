/**
 * Ponte com o Python (pywebview).
 *
 * Python → UI: o backend chama `window.hud.*` (mesma API do HUD antigo) e aqui tudo vira
 * estado no store. UI → Python: `api.*` chama `window.pywebview.api.*`; fora do app,
 * cai no modo demonstração.
 */
import { useToast } from './composables/useToast'
import { useChatStore } from './Stores/chat'
import { useSettingsStore } from './Stores/settings'

let store = null

const noop = () => {}

export function installBridge(pinia) {
  store = useChatStore(pinia)

  window.hud = {
    setState: (s) => store.setVoice(s),
    setMic: (on) => store.setMic(on),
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

  const settings = useSettingsStore(pinia)
  const connect = () => {
    store.appMode = true
    window.pywebview.api.ready()
    settings.load()
  }
  if (window.pywebview?.api) connect()
  else {
    window.addEventListener('pywebviewready', connect, { once: true })
    // no navegador o evento nunca vem: modo demonstração
    setTimeout(() => store.appMode || settings.load(), 400)
  }
}

const py = () => window.pywebview.api

export const api = {
  toggleMic() {
    if (store.appMode) return window.pywebview.api.toggle_mic()
    demo.toggleMic()
  },
  sendText(text) {
    if (store.appMode) return window.pywebview.api.send_text(text)
    demo.sendText(text)
  },
  // configurações: todas devolvem Promise
  getSettings: () => (store.appMode ? py().get_settings() : demo.getSettings()),
  saveSettings: (patch) => (store.appMode ? py().save_settings(patch) : demo.ok()),
  apply: (patch) => (store.appMode ? py().apply(patch) : demo.apply(patch)),
  models: () => (store.appMode ? py().models() : demo.models()),
  voices: (language) => (store.appMode ? py().voices(language) : demo.voices(language)),
  voiceSample: (voice, name, language) => (store.appMode ? py().voice_sample(voice, name, language) : demo.sample()),
  setApiKey: (key) => (store.appMode ? py().set_api_key(key) : demo.setApiKey(key)),
  removeApiKey: () => (store.appMode ? py().remove_api_key() : demo.removeApiKey()),
  audioDevices: () => (store.appMode ? py().audio_devices() : demo.audioDevices()),
  setAudio: (patch) => (store.appMode ? py().set_audio(patch) : demo.setAudio(patch)),
  micLevel: () => (store.appMode ? py().mic_level() : Promise.resolve(Math.random() * 0.4)),
  clearConversation: () => (store.appMode ? py().clear_conversation() : demo.clearConversation())
}

const wait = (ms, value) => new Promise((resolve) => setTimeout(() => resolve(value), ms))
const demoVoice = (id, name, gender, pitch, context, description, language, classic = false) => ({ id, name, gender, pitch, context, description, language, classic })
const DEMO_CLASSIC = [
  demoVoice('kore', 'Kore', 'female', 'medium', 'Enterprise Agent', 'Firm and clear.', 'en-US', true),
  demoVoice('achird', 'Achird', 'male', 'low', 'Conversational / Edu', 'Friendly, approachable and warm.', 'en-US', true),
  demoVoice('aoede', 'Aoede', 'female', 'medium', 'Content & Media', 'Breezy, light and relaxed.', 'en-US', true),
  demoVoice('charon', 'Charon', 'male', 'low', 'Enterprise Agent', 'Informative and smooth.', 'en-US', true)
]
const DEMO_NATIVE = {
  'pt-BR': [
    demoVoice('pt-br-concierge-3', 'Concierge 3', 'female', 'medium', 'Enterprise Agent', '30-year-old Executive Assistant from Brazil. Clear and welcoming.', 'pt-BR'),
    demoVoice('pt-br-advisor-1', 'Authoritative Advisor 1', 'female', 'medium', 'Enterprise Agent', '41-year-old Lawyer from Brazil. Professional yet approachable.', 'pt-BR'),
    demoVoice('pt-br-tutor-2', 'Tutor 2', 'male', 'low', 'Conversational / Edu', '45-year-old Teacher from Brazil. Deep, calm and patient.', 'pt-BR'),
    demoVoice('pt-br-assistant-4', 'Digital Assistant 4', 'female', 'high', 'Conversational / Edu', '26-year-old smart-home assistant from Brazil. Light and upbeat.', 'pt-BR')
  ],
  en: [
    demoVoice('en-us-concierge-2', 'Concierge 2', 'female', 'medium', 'Enterprise Agent', '30-year-old Executive Assistant from Chicago. Warm and precise.', 'en-US'),
    demoVoice('en-us-tutor-1', 'Tutor 1', 'male', 'low', 'Conversational / Edu', '47-year-old Teacher from Boston. Calm and patient.', 'en-US')
  ]
}
const DEMO_SETTINGS = {
  values: { language: 'pt-BR', theme: 'dark', assistant_name: 'Elyder', user_name: '', voice: 'kore', model: 'gemini-3.8-live' },
  sources: { language: 'padrão', theme: 'padrão', assistant_name: 'importado', user_name: 'padrão', voice: 'importado', model: 'importado' },
  online: true,
  key: { saved: true, vault: true }
}
// ?nokey na URL abre a demonstração sem chave (tela "Conectar ao Gemini")
if (typeof location !== 'undefined' && new URLSearchParams(location.search).has('nokey')) {
  Object.assign(DEMO_SETTINGS, { online: false, key: { saved: false, vault: false } })
}

/** Modo demonstração (navegador, sem Python): simula um turno para desenvolver a UI. */
const demo = {
  timer: null,
  ok: () => wait(50, { ok: true }),
  getSettings: () => wait(50, structuredClone(DEMO_SETTINGS)),
  apply: (patch) => wait(1200, patch.model === 'quebrado' ? { ok: false, error: 'modelo recusado' } : { ok: true }),
  // "ruim" faz o papel de uma chave recusada pela API
  setApiKey: (key) => {
    if (key.trim() === 'ruim') return wait(900, { ok: false, error: 'a API recusou esta chave (API key not valid)' })
    Object.assign(DEMO_SETTINGS, { online: true, key: { saved: true, vault: true } })
    return wait(900, { ok: true, warning: '' })
  },
  removeApiKey: () => {
    Object.assign(DEMO_SETTINGS, { online: false, key: { saved: false, vault: false } })
    return wait(300, { ok: true })
  },
  models: () =>
    wait(300, {
      items: [
        { id: 'gemini-3.8-live', name: 'Gemini 3.8 Live', recommended: true, preview: false, native_voices: false },
        { id: 'gemini-4-live', name: 'Gemini 4 Live', recommended: false, preview: false, native_voices: true },
        { id: 'gemini-3.1-flash-live-preview', name: 'Gemini 3.1 Flash Live Preview', recommended: false, preview: true, native_voices: false }
      ],
      stale: false
    }),
  voices: (language) => wait(300, { items: [...(DEMO_NATIVE[language] || []), ...DEMO_CLASSIC], stale: false }),
  audioDevices: () =>
    wait(200, {
      inputs: ['Microfone (2- FIFINE Microphone', 'Microfone (2- USB Audio)'],
      outputs: ['4 - SAMSUNG (3- AMD High Defini', 'Fones de ouvido (High Definitio'],
      missing: { mic: false, speaker: false }
    }),
  setAudio: async () => ({ ok: true, ...(await demo.audioDevices()) }),
  clearConversation() {
    store.setHistory([])
    return wait(500, { ok: true, warning: '' })
  },
  // sem Python não há áudio: devolve um WAV curto e silencioso
  sample: () => wait(900, { url: 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=' }),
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
