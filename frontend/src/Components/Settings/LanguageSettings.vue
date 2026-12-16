<script setup>
// Aba Idioma do Global: tela e conversa mudam juntas ao aplicar (o assistente reconecta).
import { LANGUAGE_NAMES } from '@/locales/i18n'
import { voiceFits } from '@/Stores/settings'

const emit = defineEmits(['navigate'])
const settings = useSettingsStore()
const { t } = useI18n()

const languages = Object.entries(LANGUAGE_NAMES).map(([value, label]) => ({ value, label }))
// a voz em uso é de outro idioma: oferece escolher uma do idioma novo
const voiceMismatch = computed(() => !settings.switchingLanguage && !voiceFits(settings.applied.voice, settings.applied.language))
</script>

<template>
  <div>
    <p class="sub">{{ t('settings.global.languageSub') }}</p>
    <div
      :class="{ busy: settings.switchingLanguage }"
      :aria-busy="settings.switchingLanguage"
    >
      <SegmentedControl
        v-model="settings.draft.language"
        :options="languages"
        :label="t('settings.tabs.language')"
      />
    </div>
    <p
      v-if="settings.switchingLanguage"
      class="note"
      aria-live="polite"
    >
      <AppIcon
        icon="ri:loader-4-line"
        class="spin"
      />
      {{ t('settings.global.switching') }}
    </p>
    <p
      v-else-if="voiceMismatch"
      class="note warn"
    >
      {{ t('settings.global.voiceMismatch') }}
      <button
        type="button"
        class="link"
        @click="emit('navigate', 'assistant', 'voice')"
      >
        {{ t('settings.global.chooseVoice') }}
      </button>
    </p>
  </div>
</template>

<style scoped>
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 14px;
}
.busy {
  opacity: 0.6;
  pointer-events: none;
}
.note {
  font-size: 12px;
  color: var(--ely-ink-3);
  margin: 10px 0 0;
  display: flex;
  gap: 6px;
  align-items: baseline;
  flex-wrap: wrap;
}
.note.warn {
  color: var(--ely-amber);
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
.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
