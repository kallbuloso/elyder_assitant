<script setup>
const chat = useChatStore()
const facts = useFactsStore()
const { t } = useI18n()
const scroller = ref(null)

// rola para o fim quando chega conteúdo, a menos que a pessoa tenha subido para ler
let stick = true
const onScroll = () => {
  const el = scroller.value
  stick = el.scrollHeight - el.scrollTop - el.clientHeight < 80
}
const toBottom = () => nextTick(() => stick && scroller.value && (scroller.value.scrollTop = scroller.value.scrollHeight))
watch(() => [chat.messages.length, chat.messages.at(-1)?.text, chat.messages.at(-1)?.final, chat.voice, facts.card?.state], toBottom)
watch(
  () => chat.messages,
  () => {
    stick = true
    toBottom()
  }
)

// "digitando" só enquanto pensa e a resposta ainda não começou
const showTyping = computed(() => chat.thinking && chat.messages.at(-1)?.role !== 'assistant')
</script>

<template>
  <main
    ref="scroller"
    class="scroll"
    @scroll.passive="onScroll"
  >
    <div
      class="thread"
      role="log"
      aria-live="polite"
    >
      <div
        v-if="!chat.messages.length"
        class="empty"
      >
        <h1>{{ t('empty.title') }}</h1>
        <p>{{ t('empty.text') }}</p>
      </div>
      <template
        v-for="item in chat.timeline"
        :key="item.type === 'day' ? `d-${item.key}` : item.msg.id"
      >
        <DaySeparator
          v-if="item.type === 'day'"
          :day-key="item.key"
        />
        <MessageItem
          v-else
          :msg="item.msg"
        />
      </template>
      <div
        v-if="showTyping"
        class="typing-row"
      >
        <span
          class="av"
          aria-hidden="true"
        />
        <TypingDots />
      </div>
    </div>
  </main>
</template>

<style scoped>
.scroll {
  overflow-y: auto;
  min-height: 0;
}
.thread {
  max-width: var(--ely-column);
  margin: 0 auto;
  padding: 28px 24px 12px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.empty {
  margin: 18vh auto 0;
  text-align: center;
  color: var(--ely-ink-2);
}
.empty h1 {
  font-size: 22px;
  font-weight: 600;
  color: var(--ely-ink);
  margin: 0 0 6px;
}
.empty p {
  margin: 0;
}
.typing-row {
  display: flex;
  gap: 12px;
  align-items: center;
}
.av {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: radial-gradient(circle at 38% 34%, #fff3ea 0 10%, #ffc6a6 26%, #1f9a92 60%, #0c4a47);
}
</style>
