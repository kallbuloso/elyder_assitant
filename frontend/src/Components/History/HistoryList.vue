<script setup>
const history = useHistoryStore()
const settings = useSettingsStore()
const { t } = useI18n()
const { dateTime } = useMoment()

const root = ref(null)
const asking = ref('') // id da conversa que espera o segundo clique
const failed = ref(null) // { id, reason }

const focus = async (selector) => {
  await nextTick()
  root.value?.querySelector(selector)?.focus()
}
// o foco vai para Cancelar: um Enter repetido não apaga
const ask = (id) => {
  asking.value = id
  failed.value = null
  focus('[data-cancel]')
}
const cancel = (id) => {
  asking.value = ''
  focus(`[data-delete="${CSS.escape(id)}"]`)
}
const remove = async (id) => {
  const reason = await history.remove(id)
  asking.value = ''
  failed.value = reason ? { id, reason } : null
  focus(reason ? `[data-delete="${CSS.escape(id)}"]` : '.open')
}
const connect = () => {
  history.close()
  settings.openSettings('connections', 'memory')
}

// ao voltar da leitura, o foco volta para a conversa que estava aberta
let last = ''
watch(
  () => history.reading?.id,
  (id) => {
    if (id) last = id
    else if (last && history.open) focus(`[data-open="${CSS.escape(last)}"]`)
  }
)
</script>

<template>
  <div
    ref="root"
    class="list"
  >
    <p
      v-if="history.status === 'loading'"
      class="note"
      role="status"
    >
      {{ t('history.loading') }}
    </p>
    <div
      v-else-if="history.status === 'error'"
      class="note"
      role="alert"
    >
      <p>{{ t(historyReason(history.reason)) }}</p>
      <ElButton
        v-if="history.reason === 'not_configured'"
        @click="connect"
      >
        {{ t('history.connect') }}
      </ElButton>
      <ElButton
        v-else
        @click="history.load()"
      >
        {{ t('history.retry') }}
      </ElButton>
    </div>
    <p
      v-else-if="!history.items.length"
      class="note"
    >
      {{ t('history.empty') }}
    </p>
    <template v-else>
      <ul>
        <li
          v-for="c in history.visible"
          :key="c.id"
        >
          <div class="row">
            <button
              type="button"
              class="open"
              :data-open="c.id"
              @click="history.read(c.id)"
            >
              <span class="title">{{ c.title || (c.total === 0 ? t('history.emptyConversation') : t('history.untitled')) }}</span>
              <span class="meta">
                {{ dateTime(c.started) }}
                <template v-if="c.total">· {{ t('history.messages', c.total) }}</template>
              </span>
            </button>
            <button
              v-if="history.canDelete && asking !== c.id"
              type="button"
              class="link"
              :data-delete="c.id"
              :disabled="!!history.deleting"
              :aria-label="t('history.deleteThis', { title: c.title || dateTime(c.started) })"
              @click="ask(c.id)"
            >
              {{ t('history.delete') }}
            </button>
          </div>
          <div
            v-if="asking === c.id"
            class="sure"
          >
            <p>{{ t('history.sure') }}</p>
            <button
              type="button"
              class="link danger"
              :disabled="!!history.deleting"
              @click="remove(c.id)"
            >
              {{ history.deleting === c.id ? t('history.deleting') : t('history.deleteForever') }}
            </button>
            <button
              type="button"
              class="link"
              data-cancel
              :disabled="!!history.deleting"
              @click="cancel(c.id)"
            >
              {{ t('history.cancel') }}
            </button>
          </div>
          <p
            v-if="failed?.id === c.id"
            class="failed"
            role="alert"
          >
            {{ t(failed.reason === 'unknown' ? 'history.maybeDeleted' : 'history.notDeleted') }} {{ t(historyReason(failed.reason)) }}
          </p>
        </li>
      </ul>
      <ElButton
        v-if="history.hasMore"
        class="more"
        @click="history.showMore()"
      >
        {{ t('history.more') }}
      </ElButton>
    </template>
  </div>
</template>

<style scoped>
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  border-bottom: 1px solid var(--ely-line);
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
}
button {
  font: inherit;
  cursor: pointer;
}
button:focus-visible {
  outline: 2px solid var(--ely-teal);
  outline-offset: -2px;
}
.open {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 12px 8px;
  border: 0;
  border-radius: 8px;
  background: none;
  text-align: left;
  color: var(--ely-ink);
}
.open:hover {
  background: var(--ely-hover);
}
.title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.meta,
.note,
.failed,
.sure {
  font-size: 12.5px;
  color: var(--ely-ink-2);
}
.link {
  border: 0;
  background: none;
  padding: 4px 6px;
  border-radius: 4px;
  font-size: 12.5px;
  white-space: nowrap;
  color: var(--ely-ink-2);
}
.link:hover:not(:disabled) {
  color: var(--ely-ink);
  text-decoration: underline;
}
.link:disabled {
  opacity: 0.6;
  cursor: default;
}
.link.danger {
  color: var(--ely-red);
  font-weight: 600;
}
.sure {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  padding: 0 0 10px 8px;
}
.sure p {
  flex: 1 1 260px;
  margin: 0;
}
.failed {
  margin: 0;
  padding: 0 8px 10px;
  color: var(--ely-red);
}
.note {
  font-size: 14px;
}
.more {
  margin: 14px auto 0;
  display: block;
}
</style>
