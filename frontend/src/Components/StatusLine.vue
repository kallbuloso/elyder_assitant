<script setup>
const chat = useChatStore()
const connection = useConnectionView()
const { t } = useI18n()

const state = computed(() => (['listening', 'thinking', 'speaking'].includes(chat.voice) ? t(`voice.${chat.voice}`) : ''))
const hint = computed(() => (['idle', 'listening', 'speaking'].includes(chat.voice) ? `hint.${chat.voice}` : ''))
</script>

<template>
  <div
    v-if="!chat.blocked && connection !== 'reconnecting'"
    class="state"
    aria-live="polite"
  >
    <strong v-if="state">{{ state }}</strong>
    <span v-if="state && hint">·</span>
    <i18n-t
      v-if="hint"
      :keypath="hint"
      tag="span"
    >
      <template #key>
        <kbd>{{ t('hint.space') }}</kbd>
      </template>
    </i18n-t>
  </div>
</template>

<style scoped>
.state {
  max-width: var(--ely-column);
  margin: 0 auto 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ely-ink-2);
  min-height: 22px;
}
strong {
  color: var(--ely-ink);
  font-weight: 600;
}
</style>
