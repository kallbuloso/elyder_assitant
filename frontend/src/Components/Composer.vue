<script setup>
import { api } from '@/bridge'

const chat = useChatStore()
const settings = useSettingsStore()
const history = useHistoryStore()
const { t } = useI18n()
const text = ref('')
const input = ref(null)

const send = () => {
  const value = text.value.trim()
  if (!value || chat.blocked) return
  text.value = ''
  api.sendText(value)
  input.value?.focus()
}

const onKeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

// Espaço fora de campos de texto liga/desliga o microfone (push-to-talk)
useEventListener(window, 'keydown', (e) => {
  if (e.code !== 'Space' || e.repeat || chat.blocked || settings.open || history.open) return
  if (/INPUT|TEXTAREA|BUTTON|SELECT/.test(e.target.tagName) || e.target.isContentEditable) return
  e.preventDefault()
  api.toggleMic()
})
</script>

<template>
  <footer class="dock">
    <ConnectionBanner />
    <ForgetCard />
    <StatusLine />
    <form
      class="composer"
      @submit.prevent="send"
    >
      <VoiceOrb @toggle="api.toggleMic()" />
      <ElInput
        ref="input"
        v-model="text"
        type="textarea"
        :autosize="{ minRows: 1, maxRows: 6 }"
        resize="none"
        :placeholder="t('composer.placeholder', { name: settings.displayName })"
        :aria-label="t('composer.placeholder', { name: settings.displayName })"
        :disabled="chat.blocked"
        class="field"
        @keydown="onKeydown"
      />
      <ElButton
        native-type="submit"
        class="send"
        :aria-label="t('composer.send')"
        :disabled="chat.blocked || !text.trim()"
      >
        <AppIcon
          icon="ri:arrow-right-line"
          size="18"
        />
      </ElButton>
    </form>
    <p class="hint">{{ t('hint.keys') }}</p>
  </footer>
</template>

<style scoped>
.dock {
  padding: 0 24px 18px;
}
.composer {
  max-width: var(--ely-column);
  margin: 0 auto;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  background: var(--ely-surface);
  border: 1px solid var(--ely-line-2);
  border-radius: 18px;
  padding: 8px;
  transition: border-color 0.15s;
}
.composer:focus-within {
  border-color: var(--ely-teal-2);
}
.field {
  flex: 1;
  align-self: center;
}
.field :deep(.el-textarea__inner) {
  box-shadow: none;
  background: transparent;
  padding: 10px 4px;
  font-size: 15px;
  line-height: 1.5;
  color: var(--ely-ink);
}
.send {
  width: 40px;
  height: 40px;
  margin: 4px;
  border-radius: 12px;
  border: 0;
  background: var(--ely-peach);
  color: var(--ely-peach-ink);
}
.send:hover,
.send:focus-visible {
  background: var(--ely-peach-hover);
  color: var(--ely-peach-ink);
}
.send.is-disabled,
.send.is-disabled:hover {
  background: var(--ely-raised);
  color: var(--ely-ink-3);
}
.hint {
  max-width: var(--ely-column);
  margin: 8px auto 0;
  text-align: center;
  font-size: 12px;
  color: var(--ely-ink-3);
}
@media (max-height: 700px) {
  .hint {
    display: none;
  }
}
</style>
