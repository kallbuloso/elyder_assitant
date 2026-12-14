<script setup>
import { dayLabel } from '@/Stores/chat'

const props = defineProps({ dayKey: { type: String, required: true } })
const { t } = useI18n()

const label = computed(() => {
  const l = dayLabel(props.dayKey)
  return l === 'today' || l === 'yesterday' ? t(`day.${l}`) : l
})
</script>

<template>
  <div
    class="day"
    role="separator"
  >
    {{ label }}
  </div>
</template>

<style scoped>
.day {
  align-self: center;
  font-size: 12px;
  color: var(--ely-ink-3);
  padding: 2px 10px;
  border: 1px solid var(--ely-line);
  border-radius: 999px;
}
</style>
