<template>
  <span
    class="typing"
    aria-label="Pensando"
  >
    <i /><i /><i />
  </span>
</template>

<style scoped>
.typing {
  display: inline-flex;
  gap: 4px;
  padding: 8px 0;
}
.typing i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ely-ink-3);
  animation: dot 1.2s infinite;
}
.typing i:nth-child(2) {
  animation-delay: 0.15s;
}
.typing i:nth-child(3) {
  animation-delay: 0.3s;
}
@keyframes dot {
  0%,
  60%,
  100% {
    opacity: 0.25;
    transform: none;
  }
  30% {
    opacity: 1;
    transform: translateY(-3px);
  }
}
</style>
