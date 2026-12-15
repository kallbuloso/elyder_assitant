<script setup>
// Campo de colar a chave + "Testar e salvar". A chave vive só aqui até ir para o Python.
const props = defineProps({ cancelable: { type: Boolean, default: false }, label: { type: String, default: '' } })
const emit = defineEmits(['saved', 'cancel'])
const settings = useSettingsStore()
const { t } = useI18n()
const key = ref('')
const error = ref('')

const submit = async () => {
  error.value = ''
  const r = await settings.setApiKey(key.value)
  if (r.error) {
    error.value = r.error
    return
  }
  key.value = ''
  emit('saved', r.warning)
}
</script>

<template>
  <form
    class="key-input"
    @submit.prevent="submit"
  >
    <label
      class="label"
      for="api-key"
      >{{ props.label || t('settings.key.newKey') }}</label
    >
    <ElInput
      id="api-key"
      v-model="key"
      type="password"
      show-password
      autocomplete="off"
      spellcheck="false"
      :placeholder="t('settings.key.placeholder')"
      :disabled="settings.savingKey"
      :class="{ invalid: error }"
      @input="error = ''"
    />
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
        :loading="settings.savingKey"
        :disabled="!key.trim()"
      >
        {{ settings.savingKey ? t('settings.key.testing') : t('settings.key.testSave') }}
      </ElButton>
      <ElButton
        v-if="props.cancelable"
        text
        :disabled="settings.savingKey"
        @click="emit('cancel')"
      >
        {{ t('settings.key.cancel') }}
      </ElButton>
      <a
        class="get"
        href="https://aistudio.google.com/apikey"
        target="_blank"
        rel="noopener"
        >{{ t('settings.key.get') }}</a
      >
    </div>
  </form>
</template>

<style scoped>
.label {
  display: block;
  font-size: 13px;
  color: var(--ely-ink-2);
  margin-bottom: 6px;
}
.error {
  font-size: 12.5px;
  color: var(--ely-red);
  margin: 6px 0 0;
}
.invalid :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--ely-red) inset;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 12px;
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
.get {
  margin-left: auto;
  font-size: 12.5px;
  color: var(--ely-teal);
}
</style>
