<script setup>
useAppTheme()
const settings = useSettingsStore()
</script>

<template>
  <div class="shell">
    <AppHeader />
    <template v-if="settings.loaded && !settings.key.saved">
      <KeySetup />
      <span />
    </template>
    <template v-else>
      <MessageList />
      <Composer />
    </template>
    <SettingsDialog />
    <HistoryPanel />
  </div>
</template>

<style scoped>
.shell {
  height: 100%;
  display: grid;
  grid-template-rows: auto 1fr auto;
}
</style>
