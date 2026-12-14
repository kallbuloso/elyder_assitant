/**
 * Estado de conexão como a tela mostra: "reconectando" só aparece se durar mais de
 * 1,5 s. O servidor fecha sessões ociosas e o app reconecta em ~1 s; sem isso a faixa
 * piscaria a cada poucos minutos sem que nada tivesse dado errado para a pessoa.
 */
export const useConnectionView = () => {
  const chat = useChatStore()
  const raw = computed(() => chat.connection)
  const settled = refDebounced(raw, 1500)
  return computed(() => (raw.value === 'reconnecting' && settled.value !== 'reconnecting' ? 'connected' : raw.value))
}
