/**
 * Navegação da janela de Configurações com a pergunta de pendências (Slice 07).
 * Trocar de item, ou fechar, com mudança não aplicada no item atual abre a pergunta:
 * Continuar editando, Descartar ou Aplicar. Trocar de aba dentro do item não pergunta.
 *
 * `applyPage()` aplica o item atual e devolve true se deu certo.
 */
export const useSettingsNav = (applyPage) => {
  const settings = useSettingsStore()
  const guard = ref(null) // { page, tab } | { close: true }
  const pending = () => settings.pendingOf(settings.page)

  const switchTo = (page, tab) => {
    settings.page = page
    settings.tabs[page] = tab
  }

  const go = (page, tab = settings.tabs[page]) => {
    if (page === settings.page) settings.tabs[page] = tab
    else if (pending().length) guard.value = { page, tab }
    else switchTo(page, tab)
  }

  /** X, Esc e clique fora: `done` fecha de fato. */
  const requestClose = (done) => {
    if (guard.value)
      guard.value = null // Esc com a pergunta aberta: continua editando
    else if (pending().length) guard.value = { close: true }
    else done()
  }

  const proceed = () => {
    const target = guard.value
    guard.value = null
    if (target.close) settings.open = false
    else switchTo(target.page, target.tab)
  }

  const stay = () => (guard.value = null)

  const discard = () => {
    settings.discard(settings.page)
    proceed()
  }

  /** Aplica e segue; se falhar, fecha a pergunta e fica no item para corrigir. */
  const applyAndGo = async () => {
    if (await applyPage()) proceed()
    else guard.value = null
  }

  return { guard, go, requestClose, stay, discard, applyAndGo }
}
