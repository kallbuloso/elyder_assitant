<script setup>
const connection = useConnectionView()
const { t } = useI18n()
</script>

<template>
  <span
    class="chip"
    :data-state="connection"
    role="status"
  >
    <i class="dot" />
    {{ t(`connection.${connection}`) }}
  </span>
</template>

<style scoped>
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ely-ink-2);
  padding: 4px 11px;
  border: 1px solid var(--ely-line);
  border-radius: 999px;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ely-teal);
  box-shadow: 0 0 8px var(--ely-teal);
}
[data-state='connecting'] .dot,
[data-state='reconnecting'] .dot {
  background: var(--ely-amber);
  box-shadow: 0 0 8px var(--ely-amber);
  animation: blink 1s infinite;
}
[data-state='error'] .dot {
  background: var(--ely-red);
  box-shadow: none;
}
@keyframes blink {
  50% {
    opacity: 0.3;
  }
}
</style>
