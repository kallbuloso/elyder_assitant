<script setup>
// Conexões → Sofias Memory (Slice 08): endereço + chave, "Testar e salvar" só grava se o teste
// passar. A chave vive só neste campo até ir para o Python; a salva nunca volta para a tela.
const memory = useMemoryStore()
const { t, te } = useI18n()
const { notify } = useToast()

const url = ref('')
const key = ref('')
const error = ref('')

onMounted(async () => {
  await memory.load()
  url.value = memory.url
})

const STATE_ICON = {
  ok: 'ri:shield-check-line',
  unavailable: 'ri:alert-line',
  rejected: 'ri:error-warning-line',
  unsupported: 'ri:error-warning-line',
  not_configured: 'ri:plug-line'
}
const stateClass = computed(() => ({ ok: 'ok', unavailable: 'warn', not_configured: 'off' })[memory.state] || 'bad')
const canSave = computed(() => url.value.trim() && (key.value.trim() || memory.keySaved) && !memory.saving)

const reasonText = (reason, fallback) => (reason && te(`settings.memory.reason.${reason}`) ? t(`settings.memory.reason.${reason}`) : fallback)

const submit = async () => {
  if (!canSave.value) return
  error.value = ''
  const r = await memory.save(url.value, key.value.trim())
  if (r.busy) return
  if (r.error) {
    error.value = reasonText(r.reason, r.error)
    return
  }
  key.value = ''
  url.value = memory.url
  if (r.warning) notify({ type: 'warning', title: t('settings.memory.title'), text: r.warning, duration: 10000 })
  else notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.memory.saved') })
}

const remove = async () => {
  try {
    await ElMessageBox.confirm(t('settings.memory.removeText'), t('settings.memory.removeTitle'), {
      confirmButtonText: t('settings.memory.removeConfirm'),
      cancelButtonText: t('settings.memory.cancel'),
      type: 'warning'
    })
  } catch {
    return // cancelou
  }
  const err = await memory.remove()
  if (err) {
    notify({ type: 'error', title: t('settings.failedTitle'), text: err, duration: 8000 })
    return
  }
  url.value = ''
  key.value = ''
  error.value = ''
  notify({ type: 'success', title: t('settings.memory.title'), text: t('settings.memory.removed') })
}
</script>

<template>
  <form
    class="memory"
    autocomplete="off"
    @submit.prevent="submit"
  >
    <p class="sub">{{ t('settings.memory.sub') }}</p>

    <p
      class="status"
      :class="stateClass"
      role="status"
    >
      <AppIcon
        :icon="STATE_ICON[memory.state] || 'ri:alert-line'"
        size="16"
      />
      <span>{{ t(`settings.memory.state.${memory.state}`) }}</span>
    </p>

    <label class="field">
      <span class="label">{{ t('settings.memory.url') }}</span>
      <ElInput
        v-model="url"
        :placeholder="t('settings.memory.urlPlaceholder')"
        spellcheck="false"
        :disabled="memory.saving"
        :class="{ invalid: error }"
        @input="error = ''"
      />
      <small class="hint">{{ t('settings.memory.urlHint') }}</small>
    </label>

    <label class="field">
      <span class="label">{{ t('settings.memory.key') }}</span>
      <ElInput
        v-model="key"
        type="password"
        show-password
        autocomplete="new-password"
        spellcheck="false"
        :placeholder="memory.keySaved ? t('settings.memory.keyKeep') : t('settings.memory.keyPlaceholder')"
        :disabled="memory.saving"
        :class="{ invalid: error }"
        @input="error = ''"
      />
    </label>

    <p
      v-if="error"
      class="error"
      role="alert"
    >
      {{ error }}
    </p>

    <div class="row">
      <ElButton
        class="save"
        native-type="submit"
        :loading="memory.saving"
        :disabled="!canSave"
      >
        {{ memory.saving ? t('settings.memory.testing') : t('settings.memory.testSave') }}
      </ElButton>
      <ElButton
        v-if="memory.configured || memory.keySaved"
        text
        class="danger"
        :disabled="memory.saving"
        @click="remove"
      >
        {{ t('settings.memory.remove') }}
      </ElButton>
    </div>
  </form>
</template>

<style scoped>
.memory {
  max-width: 520px;
}
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 14px;
}
.status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  margin: 0 0 16px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid currentColor;
}
.status.ok {
  color: var(--ely-teal);
}
.status.warn {
  color: var(--ely-amber);
}
.status.bad {
  color: var(--ely-red);
}
.status.off {
  color: var(--ely-ink-3);
}
.field {
  display: block;
  margin-bottom: 16px;
}
.label {
  display: block;
  font-size: 13px;
  color: var(--ely-ink-2);
  margin-bottom: 6px;
}
.hint {
  display: block;
  font-size: 12px;
  color: var(--ely-ink-3);
  margin-top: 4px;
}
.error {
  font-size: 12.5px;
  color: var(--ely-red);
  margin: -6px 0 12px;
}
.invalid :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--ely-red) inset;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.save {
  border: 0;
  background: var(--ely-peach);
  color: var(--ely-peach-ink);
  font-weight: 600;
}
.save:hover,
.save:focus-visible {
  background: var(--ely-peach-hover);
  color: var(--ely-peach-ink);
}
.save.is-disabled,
.save.is-disabled:hover {
  background: var(--ely-raised);
  color: var(--ely-ink-3);
}
.danger {
  color: var(--ely-red);
}
</style>
