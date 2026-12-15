<script setup>
const settings = useSettingsStore()
const { t } = useI18n()

// o modelo em uso aparece mesmo se a lista não trouxer (ex.: saiu da conta)
const items = computed(() => {
  const list = settings.models.items
  const cur = settings.applied.model
  return cur && !list.some((m) => m.id === cur) ? [{ id: cur, name: cur, recommended: false, preview: false }, ...list] : list
})
</script>

<template>
  <div>
    <p
      v-if="settings.models.stale"
      class="note"
    >
      {{ t('settings.stale') }}
    </p>
    <p
      v-if="settings.models.error"
      class="note error"
    >
      {{ settings.models.error }}
      <button
        type="button"
        class="link"
        @click="settings.loadModels(true)"
      >
        {{ t('settings.retry') }}
      </button>
    </p>
    <p
      v-if="settings.models.loading && !settings.models.items.length"
      class="note"
    >
      {{ t('settings.model.loading') }}
    </p>
    <div
      class="models"
      role="radiogroup"
      :aria-label="t('settings.model.title')"
    >
      <div
        v-for="m in items"
        :key="m.id"
        class="model"
        role="radio"
        tabindex="0"
        :aria-checked="settings.draft.model === m.id"
        @click="settings.draft.model = m.id"
        @keydown.enter.prevent="settings.draft.model = m.id"
        @keydown.space.prevent="settings.draft.model = m.id"
      >
        <span
          class="radio"
          aria-hidden="true"
        />
        <span class="name">
          {{ m.name }}
          <span
            v-if="m.recommended"
            class="tag rec"
            >{{ t('settings.model.recommended') }}</span
          >
          <span
            v-if="m.native_voices"
            class="tag"
            >{{ t('settings.model.nativeVoices') }}</span
          >
          <span
            v-if="m.preview"
            class="tag"
            >{{ t('settings.model.preview') }}</span
          >
          <span
            v-if="settings.applied.model === m.id"
            class="tag cur"
            >{{ t('settings.current') }}</span
          >
        </span>
        <span class="id">{{ m.id }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.models {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.model {
  display: grid;
  grid-template-columns: 18px 1fr;
  gap: 2px 10px;
  padding: 9px 10px;
  border: 1px solid var(--ely-line);
  border-radius: 11px;
  cursor: pointer;
  align-items: center;
}
.model:hover {
  background: var(--ely-hover);
}
.model:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: 1px;
}
.model[aria-checked='true'] {
  border-color: var(--ely-teal-2);
  background: color-mix(in srgb, var(--ely-teal-2) 10%, transparent);
}
.radio {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1.5px solid var(--ely-line-2);
  display: grid;
  place-items: center;
}
[aria-checked='true'] .radio {
  border-color: var(--ely-teal);
}
[aria-checked='true'] .radio::after {
  content: '';
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ely-teal);
}
.name {
  font-size: 13.5px;
  font-weight: 600;
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
}
.id {
  grid-column: 2;
  font: 11.5px var(--ely-mono);
  color: var(--ely-ink-3);
}
.tag {
  font-size: 10.5px;
  font-weight: 500;
  border: 1px solid var(--ely-line-2);
  border-radius: 999px;
  padding: 0 6px;
  color: var(--ely-ink-3);
}
.tag.rec {
  color: var(--ely-peach);
  border-color: color-mix(in srgb, var(--ely-peach) 60%, transparent);
}
.tag.cur {
  color: var(--ely-teal);
  border-color: var(--ely-teal-2);
}
.note {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 8px;
}
.note.error {
  color: var(--ely-red);
}
.link {
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  font-weight: 600;
  color: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
