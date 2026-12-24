<script setup>
const settings = useSettingsStore()
const history = useHistoryStore()
const { t } = useI18n()
</script>

<template>
  <header class="top">
    <span
      class="logo"
      aria-hidden="true"
    />
    <span class="name">{{ settings.displayName }}</span>
    <span class="spacer" />
    <ConnectionChip v-if="settings.key.saved" />
    <button
      v-if="settings.key.saved"
      type="button"
      class="gear"
      :aria-label="t('history.title')"
      :title="t('history.title')"
      aria-haspopup="dialog"
      :aria-expanded="history.open"
      @click="history.show()"
    >
      <AppIcon
        icon="ri:history-line"
        size="18"
      />
    </button>
    <button
      type="button"
      class="gear"
      :aria-label="t('settings.open')"
      :title="t('settings.title')"
      aria-haspopup="dialog"
      :aria-expanded="settings.open"
      @click="settings.openSettings()"
    >
      <AppIcon
        icon="ri:settings-3-line"
        size="18"
      />
    </button>
  </header>
</template>

<style scoped>
.top {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--ely-line);
}
.logo {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: radial-gradient(circle at 38% 34%, #fff3ea 0 12%, #ffc6a6 28%, #1f9a92 62%, #0c4a47);
  box-shadow: 0 0 12px rgba(95, 216, 207, 0.35);
}
.name {
  font-weight: 600;
  font-size: 15px;
  letter-spacing: 0.01em;
}
.spacer {
  flex: 1;
}
.gear {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  border: 1px solid transparent;
  background: none;
  color: var(--ely-ink-2);
  cursor: pointer;
}
.gear:hover,
.gear:focus-visible,
.gear[aria-expanded='true'] {
  color: var(--ely-ink);
  border-color: var(--ely-line-2);
  background: var(--ely-raised);
}
</style>
