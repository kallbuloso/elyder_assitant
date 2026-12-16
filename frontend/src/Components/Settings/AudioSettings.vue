<script setup>
// Aba Áudio do Global: microfone, alto-falante e meio-duplex. Edita o rascunho; vale ao aplicar.
import { api } from '@/bridge'

const settings = useSettingsStore()
const { t } = useI18n()

const deviceOptions = (list, saved) => {
  const items = [{ value: '', label: t('settings.global.defaultDevice') }, ...list.map((name) => ({ value: name, label: name }))]
  // aparelho salvo que não está conectado: aparece marcado, para a pessoa entender
  if (saved && !list.includes(saved)) items.push({ value: saved, label: t('settings.global.disconnected', { name: saved }) })
  return items
}
const inputs = computed(() => deviceOptions(settings.audio.inputs, settings.applied.mic_device))
const outputs = computed(() => deviceOptions(settings.audio.outputs, settings.applied.speaker_device))
const halfDuplex = computed({
  get: () => settings.draft.half_duplex !== '0',
  set: (v) => (settings.draft.half_duplex = v ? '1' : '0')
})
const micChanged = computed(() => settings.draft.mic_device !== settings.applied.mic_device)

// barra de nível do microfone em uso: só enquanto a aba está aberta
const level = ref(0)
let timer = null
onMounted(() => {
  settings.loadAudio()
  if (!settings.key.saved) return
  timer = setInterval(async () => {
    level.value = Number(await api.micLevel()) || 0
  }, 120)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div
    class="audio"
    :class="{ busy: settings.audio.saving }"
  >
    <p class="sub">{{ t('settings.global.audioSub') }}</p>
    <label class="field">
      <span>{{ t('settings.global.mic') }}</span>
      <select
        v-model="settings.draft.mic_device"
        class="select"
        :aria-label="t('settings.global.mic')"
      >
        <option
          v-for="o in inputs"
          :key="o.value"
          :value="o.value"
        >
          {{ o.label }}
        </option>
      </select>
    </label>
    <div
      v-if="settings.key.saved"
      class="meter"
      role="meter"
      :aria-label="t('settings.global.level')"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuenow="Math.round(level * 100)"
    >
      <i :style="{ transform: `scaleX(${level})` }" />
    </div>
    <p
      v-if="settings.key.saved && micChanged"
      class="note indent"
    >
      {{ t('settings.global.levelNote') }}
    </p>
    <p
      v-if="settings.audio.missing.mic"
      class="note warn"
    >
      {{ t('settings.global.missingMic') }}
    </p>

    <label class="field">
      <span>{{ t('settings.global.speaker') }}</span>
      <select
        v-model="settings.draft.speaker_device"
        class="select"
        :aria-label="t('settings.global.speaker')"
      >
        <option
          v-for="o in outputs"
          :key="o.value"
          :value="o.value"
        >
          {{ o.label }}
        </option>
      </select>
    </label>
    <p
      v-if="settings.audio.missing.speaker"
      class="note warn"
    >
      {{ t('settings.global.missingSpeaker') }}
    </p>

    <label class="toggle">
      <ElSwitch v-model="halfDuplex" />
      <span>{{ t('settings.global.halfDuplex') }}</span>
    </label>
    <p class="note indent-toggle">{{ t('settings.global.halfDuplexHint') }}</p>
  </div>
</template>

<style scoped>
.audio {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 520px;
}
.busy {
  opacity: 0.6;
  pointer-events: none;
}
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 6px;
}
.field {
  display: grid;
  grid-template-columns: 110px 1fr;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--ely-ink-2);
}
.select {
  min-width: 0;
  width: 100%;
  height: 32px;
  padding: 0 8px;
  border: 1px solid var(--ely-line-2);
  border-radius: 8px;
  background: var(--ely-raised);
  color: var(--ely-ink);
  font: inherit;
  font-size: 13px;
  text-overflow: ellipsis;
  cursor: pointer;
}
.select:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: 1px;
}
.select option {
  background: var(--ely-surface);
  color: var(--ely-ink);
}
.meter {
  margin-left: 120px;
  height: 4px;
  border-radius: 2px;
  background: var(--ely-line);
  overflow: hidden;
}
.meter i {
  display: block;
  height: 100%;
  background: var(--ely-teal);
  transform-origin: left;
  transition: transform 0.1s linear;
}
.note {
  font-size: 12px;
  color: var(--ely-ink-3);
  margin: 0;
  line-height: 1.4;
}
.note.warn {
  color: var(--ely-amber);
}
.indent {
  margin-left: 120px;
}
.indent-toggle {
  margin-left: 48px;
}
.toggle {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  margin-top: 8px;
  cursor: pointer;
}
</style>
