// Do breeze-element-plus: notificações pontuais (ElNotification).
const defaultTitleByType = {
  success: 'Sucesso',
  warning: 'Atenção',
  error: 'Erro',
  info: 'Informação'
}

export const useToast = () => {
  const notify = (toast) => {
    if (!toast) return

    const type = toast.type ?? 'info'

    ElNotification({
      title: toast.title ?? defaultTitleByType[type] ?? '',
      message: toast.text ?? toast.message ?? '',
      type,
      duration: toast.duration ?? 4500,
      position: 'top-right'
    })
  }

  return { notify }
}
