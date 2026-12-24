const KNOWN = {
  not_configured: 'history.reason.notConfigured',
  unsupported: 'history.reason.unsupported',
  rejected: 'history.reason.rejected',
  not_listed: 'history.reason.notListed',
  gone: 'history.reason.gone',
  unknown: 'history.reason.unknown'
}

/** Chave do texto que explica por que uma conversa antiga não abriu ou não foi apagada. */
export const historyReason = (reason) => KNOWN[reason] || 'history.reason.unavailable'
