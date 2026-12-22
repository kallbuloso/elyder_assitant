<script setup>
// Assistente → Conversa, a parte do servidor (Slice 09, ADR 0006): a chave que manda a conversa para o
// servidor (desligada por padrão; ligar pede confirmação, desligar arquiva) e "Apagar conversas
// do servidor" (definitivo; só quando o servidor anuncia sessions.delete).
const emit = defineEmits(['navigate'])
const memory = useMemoryStore()
const { t, te } = useI18n()
const { notify } = useToast()

// a conexão é configurada em outro item: esta tela busca o estado sozinha
onMounted(() => memory.load())

const conv = computed(() => memory.conversation)
const canSwitch = computed(() => conv.value.available && !memory.switching && !memory.deleting)
const unsupported = computed(() => conv.value.available && conv.value.checked && !conv.value.supported)

const reasonText = (reason) =>
  te(`settings.conversationSync.reason.${reason}`) ? t(`settings.conversationSync.reason.${reason}`) : t('settings.conversationSync.reason.unavailable')

const confirm = async (text, title, button, type = 'warning') => {
  try {
    await ElMessageBox.confirm(text, title, { confirmButtonText: button, cancelButtonText: t('settings.memory.cancel'), type })
    return true
  } catch {
    return false // cancelou
  }
}

const toggle = async (on) => {
  if (on && !(await confirm(t('settings.conversationSync.enableText'), t('settings.conversationSync.enableTitle'), t('settings.conversationSync.enableConfirm'), 'info'))) return
  const r = await memory.switchConversation(on)
  if (r.busy) return
  if (r.reason) {
    notify({ type: 'error', title: t('settings.conversationSync.title'), text: reasonText(r.reason), duration: 8000 })
    return
  }
  notify({
    type: 'success',
    title: t('settings.conversationSync.title'),
    text: t(on ? 'settings.conversationSync.enabled' : 'settings.conversationSync.disabled'),
    duration: on ? 4000 : 8000
  })
}

const removeAll = async () => {
  if (!(await confirm(t('settings.conversationSync.deleteText'), t('settings.conversationSync.deleteTitle'), t('settings.conversationSync.deleteConfirm'), 'error'))) return
  const r = await memory.deleteServerConversations()
  if (r.busy) return
  if (r.reason) notify({ type: 'error', title: t('settings.failedTitle'), text: reasonText(r.reason), duration: 8000 })
  else if (r.failed)
    notify({
      type: 'warning',
      title: t('settings.conversationSync.title'),
      text: t('settings.conversationSync.deletePartial', { deleted: r.deleted, failed: r.failed }),
      duration: 10000
    })
  else notify({ type: 'success', title: t('settings.conversationSync.title'), text: t('settings.conversationSync.deleted', { n: r.deleted }) })
}
</script>

<template>
  <section class="conversation">
    <h3 class="title">{{ t('settings.conversationSync.title') }}</h3>

    <div class="switch-row">
      <div class="text">
        <span class="label">{{ t('settings.conversationSync.switch') }}</span>
        <small class="hint">{{ t('settings.conversationSync.hint') }}</small>
      </div>
      <ElSwitch
        :model-value="conv.enabled"
        :disabled="!canSwitch"
        :loading="memory.switching"
        :aria-label="t('settings.conversationSync.switch')"
        @update:model-value="toggle"
      />
    </div>

    <p
      v-if="memory.loaded && !conv.available"
      class="note"
    >
      {{ t('settings.conversationSync.needConnection') }}
      <button
        type="button"
        class="link"
        @click="emit('navigate', 'connections', 'memory')"
      >
        {{ t('settings.conversationSync.openConnections') }}
      </button>
    </p>
    <p
      v-else-if="unsupported"
      class="note bad"
    >
      {{ t('settings.conversationSync.reason.unsupported') }}
    </p>
    <p
      v-else-if="conv.enabled && conv.paused === 'archived'"
      class="note bad"
      role="status"
    >
      {{ t('settings.conversationSync.archivedPaused') }}
    </p>
    <p
      v-else-if="conv.enabled"
      class="note"
      :class="{ warn: conv.pending }"
      role="status"
    >
      {{ conv.pending ? t('settings.conversationSync.pending', { n: conv.pending }, conv.pending) : t('settings.conversationSync.synced') }}
    </p>

    <ElButton
      v-if="conv.available && conv.can_delete"
      text
      class="danger"
      :loading="memory.deleting"
      :disabled="memory.switching"
      @click="removeAll"
    >
      {{ t('settings.conversationSync.delete') }}
    </ElButton>
  </section>
</template>

<style scoped>
.conversation {
  max-width: 520px;
  margin-top: 26px;
  padding-top: 18px;
  border-top: 1px solid var(--ely-line);
}
.title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ely-ink);
  margin: 0 0 12px;
}
.switch-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.label {
  display: block;
  font-size: 13px;
  color: var(--ely-ink-2);
}
.hint {
  display: block;
  font-size: 12px;
  color: var(--ely-ink-3);
  margin-top: 4px;
}
.note {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 10px 0 0;
}
.note.warn {
  color: var(--ely-amber);
}
.note.bad {
  color: var(--ely-red);
}
.link {
  border: 0;
  padding: 0;
  background: none;
  font: inherit;
  color: var(--ely-teal-2);
  text-decoration: underline;
  cursor: pointer;
}
.danger {
  margin-top: 12px;
  padding-left: 0;
  color: var(--ely-red);
}
</style>
