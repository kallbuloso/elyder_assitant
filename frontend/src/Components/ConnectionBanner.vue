<script setup>
const chat = useChatStore()
const connection = useConnectionView()
const { t } = useI18n()
</script>

<template>
  <div
    v-if="connection === 'reconnecting' || connection === 'error'"
    class="banner"
    :data-state="connection"
    role="alert"
  >
    <AppIcon
      :icon="connection === 'error' ? 'ri:error-warning-line' : 'ri:refresh-line'"
      size="16"
      class="icon"
    />
    <template v-if="connection === 'reconnecting'">
      <b>{{ t('banner.reconnecting') }}</b> {{ t('banner.reconnectingDetail') }}
    </template>
    <template v-else>
      <b>{{ t('banner.error') }}</b> {{ chat.connectionDetail }}
    </template>
  </div>
</template>

<style scoped>
.banner {
  max-width: var(--ely-column);
  margin: 0 auto 10px;
  padding: 9px 14px;
  border-radius: 10px;
  font-size: 13.5px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.banner[data-state='reconnecting'] {
  background: rgba(240, 194, 122, 0.08);
  border: 1px solid rgba(240, 194, 122, 0.3);
  color: var(--ely-amber);
}
.banner[data-state='reconnecting'] .icon {
  animation: spin 1.2s linear infinite;
}
.banner[data-state='error'] {
  background: rgba(240, 138, 122, 0.08);
  border: 1px solid rgba(240, 138, 122, 0.3);
  color: var(--ely-red);
}
b {
  font-weight: 600;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
