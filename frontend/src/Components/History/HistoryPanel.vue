<script setup>
// Conversas antigas (Slice 12): lista e leitura no mesmo painel lateral.
const history = useHistoryStore()
const { t } = useI18n()
const { dateTime } = useMoment()
</script>

<template>
  <ElDrawer
    :model-value="history.open"
    direction="rtl"
    size="min(560px, 92vw)"
    class="history-drawer"
    :title="history.reading ? t('history.reading') : t('history.title')"
    destroy-on-close
    @close="history.close()"
  >
    <template
      v-if="history.reading"
      #header="{ titleId, titleClass }"
    >
      <button
        type="button"
        class="back"
        :aria-label="t('history.back')"
        :title="t('history.back')"
        @click="history.back()"
      >
        <AppIcon
          icon="ri:arrow-left-line"
          size="18"
        />
      </button>
      <span
        :id="titleId"
        :class="titleClass"
      >
        {{ dateTime(history.reading.started) || t('history.reading') }}
      </span>
    </template>
    <HistoryReader v-if="history.reading" />
    <HistoryList v-show="!history.reading" />
  </ElDrawer>
</template>

<style scoped>
.back {
  flex: none;
  width: 32px;
  height: 32px;
  margin-right: 10px;
  display: grid;
  place-items: center;
  border: 1px solid var(--ely-line-2);
  border-radius: 9px;
  background: none;
  color: var(--ely-ink-2);
  cursor: pointer;
}
.back:hover,
.back:focus-visible {
  color: var(--ely-ink);
  background: var(--ely-hover);
}
</style>
