<script setup>
// Grupo de botões exclusivos (como um rádio), no estilo do mockup C.
defineProps({
  options: { type: Array, required: true }, // [{ value, label, icon? }]
  label: { type: String, default: '' },
  size: { type: String, default: 'default' }
})
const model = defineModel({ type: String, default: '' })
</script>

<template>
  <div
    class="seg"
    :class="size"
    role="radiogroup"
    :aria-label="label"
  >
    <button
      v-for="opt in options"
      :key="opt.value"
      type="button"
      role="radio"
      :aria-checked="model === opt.value"
      @click="model = opt.value"
    >
      <AppIcon
        v-if="opt.icon"
        :icon="opt.icon"
      />
      {{ opt.label }}
    </button>
  </div>
</template>

<style scoped>
.seg {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  background: var(--ely-bg);
  border: 1px solid var(--ely-line-2);
  border-radius: 10px;
  padding: 3px;
  gap: 3px;
}
button {
  border: 0;
  background: none;
  border-radius: 7px;
  padding: 6px 8px;
  font: inherit;
  font-size: 13px;
  color: var(--ely-ink-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  white-space: nowrap;
}
button:hover {
  color: var(--ely-ink);
}
button:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: 1px;
}
button[aria-checked='true'] {
  background: var(--ely-surface);
  color: var(--ely-ink);
  font-weight: 600;
  box-shadow: 0 0 0 1px var(--ely-line-2);
}
.small button {
  padding: 3px 6px;
  font-size: 12px;
}
</style>
