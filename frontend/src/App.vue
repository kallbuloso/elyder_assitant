<script setup>
useAppTheme()
</script>

<template>
  <div class="shell">
    <AppHeader />
    <MessageList />
    <Composer />
    <SettingsDrawer />
  </div>
</template>

<style scoped>
.shell {
  height: 100%;
  display: grid;
  grid-template-rows: auto 1fr auto;
}
</style>
