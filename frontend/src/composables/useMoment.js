/** Datas e horas no idioma da tela; texto vazio quando a data não é válida. */
export const useMoment = () => {
  const { locale } = useI18n()
  const format = (ts, options) => {
    const d = new Date(ts || '')
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleString(locale.value.replace('_', '-'), options)
  }
  return {
    dateTime: (ts) => format(ts, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }),
    time: (ts) => format(ts, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
  }
}
