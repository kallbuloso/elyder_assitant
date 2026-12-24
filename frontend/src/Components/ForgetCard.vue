<script setup>
// "Apagar este fato?" (Slice 11): o texto é o do fato que o app vai apagar. O "sim" por voz também vale.
const facts = useFactsStore()
const { t } = useI18n()
const { notify } = useToast()

const card = computed(() => facts.card)
const pending = computed(() => ['waiting', 'deleting'].includes(card.value?.state))
const title = computed(() => t(pending.value ? 'facts.cardTitle' : `facts.result.${card.value.state}`))
const note = computed(() => {
  const { state, reason } = card.value
  if (pending.value) return t('facts.cardNote')
  if (state === 'gone') return ''
  return t(state === 'deleted' ? 'facts.stillInChat' : factReason(state, reason))
})

const answer = async (del) => {
  if (!(await facts.answer(del))) notify({ type: 'info', title: t('facts.expired') })
}
</script>

<template>
  <div aria-live="polite">
    <section
      v-if="card"
      class="card"
      :data-state="card.state"
      role="group"
      :aria-label="title"
    >
      <div class="body">
        <b>{{ title }}</b>
        <p
          v-if="card.text"
          class="fact"
        >
          {{ card.text }}
        </p>
        <p v-if="note">{{ note }}</p>
      </div>
      <div class="buttons">
        <template v-if="pending">
          <ElButton
            :disabled="card.state === 'deleting'"
            @click="answer(false)"
          >
            {{ t('facts.cancel') }}
          </ElButton>
          <ElButton
            class="danger"
            :loading="card.state === 'deleting'"
            @click="answer(true)"
          >
            {{ card.state === 'deleting' ? t('facts.deleting') : t('facts.delete') }}
          </ElButton>
        </template>
        <ElButton
          v-else
          @click="answer(false)"
        >
          {{ t('facts.close') }}
        </ElButton>
      </div>
    </section>
  </div>
</template>

<style scoped>
.card {
  max-width: var(--ely-column);
  margin: 0 auto 10px;
  padding: 12px 14px;
  border: 1px solid var(--ely-line-2);
  border-left: 3px solid var(--ely-red);
  border-radius: 12px;
  background: var(--ely-raised);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
  font-size: 13.5px;
}
.card[data-state='deleted'],
.card[data-state='gone'] {
  border-left-color: var(--ely-teal);
}
.card[data-state='unknown'] {
  border-left-color: var(--ely-amber);
}
.body {
  flex: 1 1 300px;
  min-width: 0;
}
b {
  font-weight: 600;
}
p {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ely-ink-2);
}
.fact {
  font-size: 15px;
  color: var(--ely-ink);
  overflow-wrap: anywhere;
  max-height: 7.5em;
  overflow-y: auto;
}
.buttons {
  display: flex;
  margin-left: auto;
}
.danger {
  color: var(--ely-red);
  border-color: var(--ely-red);
}
</style>
