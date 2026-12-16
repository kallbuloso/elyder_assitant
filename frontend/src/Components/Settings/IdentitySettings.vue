<script setup>
// Aba Identidade do Assistente: nome dele e como ele trata você (pede Aplicar).
const settings = useSettingsStore()
const { t } = useI18n()
const isPending = (key) => settings.pending.includes(key)
</script>

<template>
  <div class="identity">
    <p class="sub">{{ t('settings.identity.sub') }}</p>
    <label class="field">
      <span class="label">
        {{ t('settings.identity.assistant') }}
        <i
          v-if="isPending('assistant_name')"
          class="dot"
        />
      </span>
      <ElInput
        v-model="settings.draft.assistant_name"
        maxlength="40"
        :class="{ invalid: !settings.nameValid }"
      />
      <span
        v-if="!settings.nameValid"
        class="error"
        >{{ t('settings.identity.required') }}</span
      >
    </label>
    <label class="field">
      <span class="label">
        {{ t('settings.identity.user') }}
        <i
          v-if="isPending('user_name')"
          class="dot"
        />
      </span>
      <ElInput
        v-model="settings.draft.user_name"
        maxlength="40"
        :placeholder="t('settings.identity.userPlaceholder')"
      />
    </label>
  </div>
</template>

<style scoped>
.identity {
  max-width: 460px;
}
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 14px;
}
.field {
  display: block;
  margin-bottom: 16px;
}
.label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ely-ink-2);
  margin-bottom: 6px;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ely-peach);
  display: inline-block;
}
.error {
  display: block;
  font-size: 12px;
  color: var(--ely-red);
  margin-top: 4px;
}
.invalid :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--ely-red) inset;
}
</style>
