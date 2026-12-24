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
import { useFactsStore } from './Stores/facts'
import { useMemoryStore } from './Stores/memory'
import { i18n } from './locales/i18n'

let store = null

const noop = () => {}

export function installBridge(pinia) {
  store = useChatStore(pinia)
  const facts = useFactsStore(pinia)

  window.hud = {
    setState: (s) => store.setVoice(s),
    setMic: (on) => store.setMic(on),
    setLevel: (v) => store.setLevel(v),
    chat: (id, role, text, final = true, via = '') => store.upsert(id, role, text, final, via),
    setHistory: (turns) => {
      facts.reset() // as mensagens ganham ids novos
      store.setHistory(turns)
    },
    // memórias na tela (Slice 11)
    addRecall: (msgId, list) => facts.addRecall(msgId, list),
    factGone: (id) => facts.gone(id),
    setForgetCard: (card) => facts.setCard(card),
    notSaved: () => useToast().notify({ type: 'warning', title: i18n.global.t('facts.notSavedTitle'), text: i18n.global.t('facts.notSaved'), duration: 10000 }),
    setConnection: (state, detail) => store.setConnection(state, detail),
    notify: (type, text, title) => useToast().notify({ type, text, title }),
    setMemoryState: (state) => memoryChanged(useMemoryStore(pinia), state),
    setConversationSync: (status) => useMemoryStore(pinia).setConversation(status),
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

/** A memória mudou de estado (Slice 08): avisa uma vez por mudança. */
function memoryChanged(memory, state) {
  const before = memory.setState(state)
  if (before === state) return
  const t = i18n.global.t
  const title = t('settings.memory.title')
  if (state === 'unavailable') useToast().notify({ type: 'warning', title, text: t('settings.memory.down'), duration: 8000 })
  else if (state === 'rejected') useToast().notify({ type: 'error', title, text: t('settings.memory.rejectedNote'), duration: 10000 })
  else if (state === 'ok' && ['unavailable', 'rejected', 'unsupported'].includes(before)) useToast().notify({ type: 'success', title, text: t('settings.memory.back') })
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
  clearConversation: () => (store.appMode ? py().clear_conversation() : demo.clearConversation()),
  // Sofias Memory (Slice 08): a chave entra, nunca volta
  memoryStatus: () => (store.appMode ? py().memory_status() : demo.memoryStatus()),
  saveMemoryConnection: (url, key) => (store.appMode ? py().save_memory_connection(url, key) : demo.saveMemory(url, key)),
  removeMemoryConnection: () => (store.appMode ? py().remove_memory_connection() : demo.removeMemory()),
  // conversa no Sofias Memory (Slice 09)
  setConversationSync: (on) => (store.appMode ? py().set_conversation_sync(on) : demo.setConversation(on)),
  deleteServerConversations: () => (store.appMode ? py().delete_server_conversations() : demo.deleteConversations()),
  // conversas antigas (Slice 12)
  oldConversations: () => (store.appMode ? py().old_conversations() : demo.oldConversations()),
  oldConversationTitles: (ids) => (store.appMode ? py().old_conversation_titles(ids) : demo.oldTitles(ids)),
  readOldConversation: (id, offset) => (store.appMode ? py().read_old_conversation(id, offset) : demo.readOld(id, offset)),
  deleteOldConversation: (id) => (store.appMode ? py().delete_old_conversation(id) : demo.deleteOld(id)),
  // memórias na tela (Slice 11)
  answerForget: (cardId, del) => (store.appMode ? py().answer_forget(cardId, del) : demo.answerForget(cardId, del)),
  forgetFact: (id) => (store.appMode ? py().forget_fact(id) : demo.forgetFact(id))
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
  // memória na demonstração: "ruim" é chave recusada; endereço com "fora" não responde
  memory: { configured: false, url: '', key_saved: false, state: 'not_configured' },
  conversation: { enabled: false, available: false, checked: false, supported: false, can_delete: false, pending: 0, paused: '' },
  memoryStatus: () => wait(50, { ...demo.memory, conversation: { ...demo.conversation } }),
  // conversa na demonstração: endereço com "antigo" não tem o contrato de Sessions
  setConversation(on) {
    if (!demo.memory.configured) return wait(100, { ok: false, reason: 'not_configured', ...demo.conversation })
    if (on && demo.memory.url.includes('antigo')) return wait(600, { ok: false, reason: 'unsupported', ...demo.conversation })
    demo.conversation = { ...demo.conversation, enabled: on, pending: on ? 3 : 0 }
    if (on) setTimeout(() => useMemoryStore().setConversation({ pending: 0 }), 1500)
    return wait(600, { ok: true, ...demo.conversation })
  },
  deleteConversations() {
    demo.conversation = { ...demo.conversation, enabled: false, pending: 0 }
    return wait(900, { ok: true, deleted: 2, failed: 0, ...demo.conversation })
  },
  saveMemory(url, key) {
    const u = String(url || '').trim()
    if (!/^https:\/\/[^\s/?#@]+|^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?/.test(u) || /[?#@]/.test(u))
      return wait(300, { ok: false, reason: 'invalid_url', error: 'endereço inválido' })
    if (!key && !demo.memory.key_saved) return wait(100, { ok: false, reason: 'invalid_key', error: 'informe a chave' })
    if (key === 'ruim') return wait(900, { ok: false, reason: 'rejected', error: 'chave recusada' })
    if (u.includes('fora')) return wait(1500, { ok: false, reason: 'unavailable', error: 'não respondeu' })
    demo.memory = { configured: true, url: u.replace(/\/+$/, ''), key_saved: true, state: 'ok' }
    const contract = !u.includes('antigo')
    demo.conversation = { ...demo.conversation, available: true, checked: true, supported: contract, can_delete: contract }
    return wait(900, { ok: true, warning: '', ...demo.memory, conversation: { ...demo.conversation } })
  },
  removeMemory() {
    demo.memory = { configured: false, url: '', key_saved: false, state: 'not_configured' }
    demo.conversation = { ...demo.conversation, available: false, checked: false, supported: false, can_delete: false }
    return wait(300, { ok: true, ...demo.memory, conversation: { ...demo.conversation } })
  },
  // conversas antigas na demonstração: 23; a primeira é longa, e a segunda não se deixa apagar.
  // ?semservidor na URL mostra o painel fora do ar
  old: Array.from({ length: 23 }, (_, i) => ({ id: `old${i}`, started: `2026-12-${String(23 - i).padStart(2, '0')}T10:0${i % 10}:00`, total: i === 2 ? 0 : i ? 6 : 130 })),
  oldConversations: () =>
    wait(
      400,
      new URLSearchParams(location.search).has('semservidor')
        ? { ok: false, reason: 'unavailable' }
        : { ok: true, can_delete: true, items: demo.old.map(({ id, started }) => ({ id, started })) }
    ),
  oldTitles: (ids) =>
    wait(500, {
      ok: true,
      items: Object.fromEntries(
        demo.old
          .filter((c) => ids.includes(c.id))
          .map((c) => [c.id, { title: c.total ? `Conversa de exemplo ${c.id.slice(3)}: o que falta para o lançamento do app?` : '', total: c.total }])
      )
    }),
  readOld(id, offset) {
    const { total, started } = demo.old.find((c) => c.id === id)
    const end = total - offset
    const from = Math.max(0, end - 100)
    const messages = Array.from({ length: end - from }, (_, i) => from + i).map((n) => ({
      id: `${id}-${n}`,
      role: n % 2 ? 'assistant' : 'user',
      text: n % 2 ? `Resposta ${n + 1}: falta revisar o design e publicar.` : `Pergunta ${n + 1}: o que falta?`,
      ts: started,
      via: 'voice'
    }))
    return wait(500, { ok: true, total, next: from ? total - from : null, messages })
  },
  deleteOld(id) {
    if (id === 'old1') return wait(700, { ok: false, reason: 'unavailable' })
    demo.old = demo.old.filter((c) => c.id !== id)
    return wait(700, { ok: true })
  },
  // memórias na demonstração: "esqueça…" abre o cartão; um fato com "chá" falha, como fora do ar
  facts: [
    { id: 'd1', text: 'O usuário prefere café sem açúcar.' },
    { id: 'd2', text: 'O usuário toma chá à noite.' }
  ],
  async forgetFact(id) {
    await wait(900)
    if (id === 'd2') return { ok: true, state: 'failed', reason: 'unavailable' }
    demo.facts = demo.facts.filter((f) => f.id !== id)
    window.hud.factGone(id)
    return { ok: true, state: 'deleted', reason: '' }
  },
  async answerForget(cardId, del) {
    const facts = useFactsStore()
    if (!del) facts.setCard(null)
    else {
      const r = await demo.forgetFact(cardId)
      if (facts.card?.id === cardId) facts.setCard({ ...facts.card, ...r, text: r.state === 'deleted' ? '' : facts.card.text })
    }
    return { ok: true }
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
    const facts = useFactsStore()
    facts.setCard(null)
    demo.timer = setTimeout(() => {
      store.setVoice('speaking')
      let answer = 'Modo demonstração: no app, a resposta do Elyder aparece aqui e é falada.'
      const about = demo.facts.find((f) => f.text.includes(/chá/i.test(text) ? 'chá' : 'café'))
      if (/esque[cç]|forget/i.test(text) && about) {
        answer = `Achei este fato: ${about.text} Posso apagar?`
        facts.setCard({ ...about, state: 'waiting', reason: '' })
      } else if (/caf[eé]|ch[aá]|coffee|tea/i.test(text)) window.hud.addRecall(`${id}-a`, demo.facts)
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
