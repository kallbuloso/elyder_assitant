<script setup>
// Aba Tema do Global: edita o rascunho; o tema só muda ao aplicar.
const settings = useSettingsStore()
const { t } = useI18n()

const themes = computed(() => [
  { value: 'dark', label: t('settings.look.dark'), icon: 'ri:moon-line' },
  { value: 'light', label: t('settings.look.light'), icon: 'ri:sun-line' },
  { value: 'system', label: t('settings.look.system'), icon: 'ri:contrast-2-line' }
])
</script>

<template>
  <div>
    <p class="sub">{{ t('settings.global.themeSub') }}</p>
    <SegmentedControl
      v-model="settings.draft.theme"
      :options="themes"
      :label="t('settings.tabs.theme')"
    />
    <p class="hint">{{ t('settings.look.hint') }}</p>
  </div>
</template>

<style scoped>
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 14px;
}
.hint {
  font-size: 12px;
  color: var(--ely-ink-3);
  margin: 10px 0 0;
}
</style>
