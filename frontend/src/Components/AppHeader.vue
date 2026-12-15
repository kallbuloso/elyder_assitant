<script setup>
const settings = useSettingsStore()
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
    <QuickMenu />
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
</style>
