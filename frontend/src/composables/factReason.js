const KNOWN = {
  unavailable: 'facts.reason.unavailable',
  rejected: 'facts.reason.rejected',
  not_supported: 'facts.reason.notSupported',
  not_configured: 'facts.reason.notConfigured',
  changed: 'facts.reason.changed',
  busy: 'facts.reason.busy'
}

/** Chave do texto que explica por que um fato não foi (ou pode não ter sido) apagado. */
export const factReason = (state, reason) => (state === 'unknown' ? 'facts.reason.noAnswer' : KNOWN[reason] || 'facts.reason.other')
