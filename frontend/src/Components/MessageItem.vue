<script setup>
const props = defineProps({ msg: { type: Object, required: true } })
const { t } = useI18n()
const { copy, copied } = useClipboard({ legacy: true, copiedDuring: 1500 })

const time = computed(() => {
  const d = new Date(props.msg.ts)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
})
</script>

<template>
  <div
    v-if="msg.role === 'user'"
    class="u-wrap"
  >
    <div
      class="u"
      :class="{ partial: !msg.final }"
    >
      {{ msg.text }}
    </div>
    <div
      v-if="msg.via === 'voice'"
      class="meta u-meta"
    >
      <AppIcon icon="ri:mic-line" />
      {{ t('message.byVoice') }}
    </div>
  </div>
  <div
    v-else
    class="a"
  >
    <span
      class="av"
      aria-hidden="true"
    />
    <p :class="{ partial: !msg.final }">{{ msg.text }}</p>
    <div
      v-if="msg.final"
      class="meta"
    >
      <span v-if="time">{{ time }}</span>
      <button
        type="button"
        class="copy"
        @click="copy(msg.text)"
      >
        <AppIcon :icon="copied ? 'ri:check-line' : 'ri:file-copy-line'" />
        {{ copied ? t('message.copied') : t('message.copy') }}
      </button>
    </div>
    <RecalledFacts
      v-if="msg.final"
      :msg-id="msg.id"
    />
  </div>
</template>

<style scoped>
.u-wrap {
  align-self: flex-end;
  max-width: 78%;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}
.u {
  background: var(--ely-raised);
  border: 1px solid var(--ely-line-2);
  padding: 9px 14px;
  border-radius: 16px 16px 4px 16px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.a {
  display: grid;
  grid-template-columns: 28px 1fr;
  column-gap: 12px;
  row-gap: 4px;
  max-width: 92%;
}
.av {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  margin-top: 2px;
  background: radial-gradient(circle at 38% 34%, #fff3ea 0 10%, #ffc6a6 26%, #1f9a92 60%, #0c4a47);
}
.a p {
  margin: 0;
  color: var(--ely-answer);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.partial {
  color: var(--ely-ink-3) !important;
  font-style: italic;
}
.meta {
  grid-column: 2;
  display: flex;
  gap: 10px;
  align-items: center;
  font-size: 12px;
  color: var(--ely-ink-3);
}
.u-meta {
  gap: 4px;
}
.copy {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  color: inherit;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s;
}
.a:hover .copy,
.copy:focus-visible {
  opacity: 1;
}
.copy:hover {
  color: var(--ely-ink);
}
</style>
