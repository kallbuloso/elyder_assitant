<script setup>
// "2 memórias consultadas" embaixo da resposta (Slice 11). Esquecer pede um segundo clique ali mesmo.
const props = defineProps({ msgId: { type: String, required: true } })
const facts = useFactsStore()
const { t } = useI18n()
const { notify } = useToast()

const open = ref(false)
const asking = ref('') // id do fato que espera o segundo clique
const deleting = ref('')
const root = ref(null)
const list = computed(() => facts.recalls[props.msgId] || [])
const listId = useId()

const ask = async (id) => {
  asking.value = id
  // o foco vai para Cancelar: um Enter repetido não apaga
  await nextTick()
  root.value?.querySelector('[data-cancel]')?.focus()
}
const cancel = async (id) => {
  asking.value = ''
  await nextTick()
  root.value?.querySelector(`[data-forget="${CSS.escape(id)}"]`)?.focus()
}
const forget = async (id) => {
  if (deleting.value) return
  deleting.value = id
  try {
    const { state, reason } = await facts.forget(id)
    const title = t(`facts.result.${state}`)
    if (state === 'deleted' || state === 'gone') notify({ type: 'success', title, text: state === 'deleted' ? t('facts.stillInChat') : '' })
    else notify({ type: state === 'unknown' ? 'warning' : 'error', title, text: t(factReason(state, reason)), duration: 8000 })
  } finally {
    deleting.value = ''
    asking.value = ''
  }
}
</script>

<template>
  <div
    v-if="list.length"
    ref="root"
    class="facts"
  >
    <button
      type="button"
      class="toggle"
      :aria-expanded="open"
      :aria-controls="listId"
      @click="open = !open"
    >
      <AppIcon :icon="open ? 'ri:arrow-down-s-line' : 'ri:arrow-right-s-line'" />
      {{ t('facts.consulted', list.length) }}
    </button>
    <ul
      v-show="open"
      :id="listId"
    >
      <li
        v-for="fact in list"
        :key="fact.id"
      >
        <span class="text">{{ fact.text }}</span>
        <span
          v-if="asking === fact.id"
          class="actions"
        >
          <span class="sure">{{ t('facts.sure') }}</span>
          <button
            type="button"
            class="danger"
            :disabled="!!deleting"
            @click="forget(fact.id)"
          >
            {{ deleting === fact.id ? t('facts.deleting') : t('facts.delete') }}
          </button>
          <button
            type="button"
            data-cancel
            :disabled="!!deleting"
            @click="cancel(fact.id)"
          >
            {{ t('facts.cancel') }}
          </button>
        </span>
        <button
          v-else
          type="button"
          :data-forget="fact.id"
          :disabled="!!deleting"
          :aria-label="t('facts.forgetThis', { fact: fact.text })"
          @click="ask(fact.id)"
        >
          {{ t('facts.forget') }}
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.facts {
  grid-column: 2;
  font-size: 12.5px;
  color: var(--ely-ink-3);
}
button {
  background: none;
  border: 0;
  padding: 2px 4px;
  border-radius: 4px;
  font: inherit;
  color: var(--ely-ink-2);
  cursor: pointer;
  white-space: nowrap;
}
button:hover:not(:disabled) {
  color: var(--ely-ink);
  text-decoration: underline;
}
button:focus-visible {
  outline: 2px solid var(--ely-teal);
}
button:disabled {
  cursor: default;
  opacity: 0.6;
}
.toggle {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: -4px;
  color: var(--ely-ink-3);
}
.danger {
  color: var(--ely-red);
  font-weight: 600;
}
.danger:hover:not(:disabled) {
  color: var(--ely-red);
}
ul {
  list-style: none;
  margin: 4px 0 0;
  padding: 0 0 0 10px;
  border-left: 2px solid var(--ely-line-2);
}
li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: 2px 12px;
  padding: 3px 0;
}
.text {
  flex: 1 1 240px;
  color: var(--ely-ink-2);
  overflow-wrap: anywhere;
}
.actions {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}
</style>
