<script setup>
// Aba "Chave" do painel: status, trocar (testa antes) e remover (com confirmação).
const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()
const changing = ref(false)

const saved = (warning) => {
  changing.value = false
  if (warning) notify({ type: 'warning', title: t('settings.key.title'), text: warning, duration: 10000 })
  else notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.key.changed') })
}

const remove = async () => {
  try {
    await ElMessageBox.confirm(t('settings.key.removeText'), t('settings.key.removeTitle'), {
      confirmButtonText: t('settings.key.removeConfirm'),
      cancelButtonText: t('settings.key.cancel'),
      type: 'warning'
    })
  } catch {
    return // cancelou
  }
  const error = await settings.removeApiKey()
  if (error) notify({ type: 'error', title: t('settings.failedTitle'), text: error, duration: 8000 })
  else notify({ type: 'success', title: t('settings.key.title'), text: t('settings.key.removed') })
}
</script>

<template>
  <div class="key">
    <p class="status">
      <AppIcon
        :icon="settings.key.vault ? 'ri:shield-check-line' : 'ri:alert-line'"
        :class="settings.key.vault ? 'ok' : 'warn'"
        size="18"
      />
      <span>
        {{ settings.key.vault ? t('settings.key.saved') : t('settings.key.session') }}
        <small>{{ t('settings.key.hidden') }}</small>
      </span>
    </p>

    <KeyInput
      v-if="changing"
      cancelable
      @saved="saved"
      @cancel="changing = false"
    />
    <div
      v-else
      class="actions"
    >
      <ElButton @click="changing = true">{{ t('settings.key.change') }}</ElButton>
      <ElButton
        text
        class="danger"
        @click="remove"
      >
        {{ t('settings.key.remove') }}
      </ElButton>
    </div>
  </div>
</template>

<style scoped>
.status {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  font-size: 13.5px;
  margin: 0 0 12px;
}
.status small {
  display: block;
  font-size: 12px;
  color: var(--ely-ink-3);
}
.ok {
  color: var(--ely-teal);
}
.warn {
  color: var(--ely-amber);
}
.note {
  font-size: 12.5px;
  margin: 0 0 16px;
  padding: 8px 10px;
  border-radius: 9px;
  border: 1px solid color-mix(in srgb, var(--ely-amber) 50%, transparent);
  background: color-mix(in srgb, var(--ely-amber) 10%, transparent);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.danger {
  color: var(--ely-red);
}
</style>
