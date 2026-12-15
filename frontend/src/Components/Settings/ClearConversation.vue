<script setup>
// Fim da aba Identidade: apagar a conversa e começar do zero (vale na hora, sem "Aplicar").
const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()
const clearing = ref(false)

const clear = async () => {
  try {
    await ElMessageBox.confirm(t('settings.conversation.confirmText'), t('settings.conversation.confirmTitle'), {
      confirmButtonText: t('settings.conversation.confirm'),
      cancelButtonText: t('settings.conversation.cancel'),
      type: 'warning'
    })
  } catch {
    return // cancelou
  }
  clearing.value = true
  try {
    const r = await settings.clearConversation()
    if (r.error) return notify({ type: 'error', title: t('settings.failedTitle'), text: r.error, duration: 8000 })
    settings.open = false // mostra a conversa vazia
    notify({ type: 'success', title: t('settings.conversation.clear'), text: t('settings.conversation.cleared') })
  } finally {
    clearing.value = false
  }
}
</script>

<template>
  <section
    class="conversation"
    :aria-label="t('settings.conversation.title')"
  >
    <h3>{{ t('settings.conversation.title') }}</h3>
    <p>{{ t('settings.conversation.sub') }}</p>
    <ElButton
      text
      class="danger"
      :loading="clearing"
      :disabled="!settings.key.saved"
      @click="clear"
    >
      <AppIcon icon="ri:delete-bin-line" />
      <span>{{ t('settings.conversation.clear') }}</span>
    </ElButton>
  </section>
</template>

<style scoped>
.conversation {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid var(--ely-line);
}
h3 {
  font-size: 13.5px;
  font-weight: 600;
  margin: 0 0 4px;
}
p {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 8px;
}
.danger {
  color: var(--ely-red);
  margin-left: -8px;
  gap: 6px;
}
.danger span {
  margin-left: 6px;
}
</style>
