<script setup>
// Só leitura: o texto vem do servidor e é mostrado como texto, nunca como HTML.
const history = useHistoryStore()
const settings = useSettingsStore()
const { t } = useI18n()
const { time } = useMoment()

const reading = computed(() => history.reading)
const root = ref(null)
const scroller = () => root.value?.closest('.el-drawer__body')

// abre no fim, como a conversa; ao carregar as anteriores, o que se lia fica no lugar
watch(
  () => reading.value?.messages,
  async (now, before) => {
    const el = scroller()
    if (!el || !now?.length) return
    const fromEnd = before?.length ? el.scrollHeight - el.scrollTop : 0
    await nextTick()
    el.scrollTop = el.scrollHeight - fromEnd
  },
  { flush: 'pre' }
)
</script>

<template>
  <div
    v-if="reading"
    ref="root"
    class="reader"
  >
    <p
      v-if="reading.status === 'loading'"
      role="status"
      class="note"
    >
      {{ t('history.loading') }}
    </p>
    <p
      v-else-if="reading.status === 'ready' && !reading.messages.length"
      class="note"
    >
      {{ t('history.emptyConversation') }}
    </p>
    <div
      v-if="reading.reason"
      class="note"
      role="alert"
    >
      <p>{{ t(historyReason(reading.reason)) }}</p>
      <ElButton
        v-if="!['gone', 'not_listed'].includes(reading.reason)"
        @click="history.older()"
      >
        {{ t('history.retry') }}
      </ElButton>
    </div>
    <ElButton
      v-else-if="reading.status === 'ready' && reading.next"
      class="previous"
      :loading="reading.more"
      @click="history.older()"
    >
      {{ t('history.previous') }}
    </ElButton>
    <article
      v-for="m in reading.messages"
      :key="m.id"
      :class="m.role"
    >
      <header>
        <b>{{ m.role === 'user' ? t('history.you') : settings.displayName }}</b>
        <span>{{ time(m.ts) }}</span>
        <span v-if="m.via === 'voice'">· {{ t('message.byVoice') }}</span>
      </header>
      <p>{{ m.text }}</p>
    </article>
  </div>
</template>

<style scoped>
.reader {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
article header {
  display: flex;
  gap: 6px;
  font-size: 12px;
  color: var(--ely-ink-3);
}
article b {
  font-weight: 600;
  color: var(--ely-ink-2);
}
article p {
  margin: 2px 0 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--ely-answer);
}
article.user p {
  color: var(--ely-ink);
}
article.user {
  padding-left: 10px;
  border-left: 2px solid var(--ely-line-2);
}
.note {
  font-size: 14px;
  color: var(--ely-ink-2);
}
.previous {
  align-self: center;
}
</style>
