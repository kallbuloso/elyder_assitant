<script setup>
// Menu da engrenagem: o que vale na hora (tema, idioma, áudio) e a porta para o painel do
// assistente.
import { api } from '@/bridge'
import { LANGUAGE_NAMES } from '@/locales/i18n'
import { voiceFits } from '@/Stores/settings'

const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()
const visible = ref(false)

const themes = computed(() => [
  { value: 'dark', label: t('settings.look.dark'), icon: 'ri:moon-line' },
  { value: 'light', label: t('settings.look.light'), icon: 'ri:sun-line' },
  { value: 'system', label: t('settings.look.system'), icon: 'ri:contrast-2-line' }
])
const languages = Object.entries(LANGUAGE_NAMES).map(([value, label]) => ({ value, label }))

const theme = computed({ get: () => settings.applied.theme, set: (v) => settings.setTheme(v) })
const language = computed({
  get: () => settings.applied.language,
  set: async (v) => {
    const error = await settings.setLanguage(v)
    if (error) notify({ type: 'error', title: t('settings.failedTitle'), text: t('settings.quick.failed', { error }), duration: 8000 })
    else notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.quick.changed') })
  }
})
// a voz em uso é de outro idioma: oferece escolher uma do idioma novo
const voiceMismatch = computed(() => !settings.switchingLanguage && !voiceFits(settings.applied.voice, settings.applied.language))

// ---- áudio (Slice 06) ----
const audioFailed = (error) => notify({ type: 'error', title: t('settings.failedTitle'), text: t('settings.quick.audioFailed', { error }), duration: 8000 })
const deviceOptions = (list, saved) => {
  const items = [{ value: '', label: t('settings.quick.defaultDevice') }, ...list.map((name) => ({ value: name, label: name }))]
  // aparelho salvo que não está conectado: aparece marcado, para a pessoa entender
  if (saved && !list.includes(saved)) items.push({ value: saved, label: t('settings.quick.disconnected', { name: saved }) })
  return items
}
const inputs = computed(() => deviceOptions(settings.audio.inputs, settings.applied.mic_device))
const outputs = computed(() => deviceOptions(settings.audio.outputs, settings.applied.speaker_device))
const device = (key) =>
  computed({
    get: () => settings.applied[key],
    set: async (v) => {
      const error = await settings.setAudio({ [key]: v })
      if (error) audioFailed(error)
    }
  })
const mic = device('mic_device')
const speaker = device('speaker_device')
const halfDuplex = computed({
  get: () => settings.applied.half_duplex !== '0',
  set: async (v) => {
    const error = await settings.setAudio({ half_duplex: v })
    if (error) audioFailed(error)
  }
})

// barra de nível: só enquanto o menu está aberto
const level = ref(0)
let timer = null
const stopMeter = () => {
  clearInterval(timer)
  timer = null
  level.value = 0
}
watch(visible, (open) => {
  stopMeter()
  if (!open) return
  settings.loadAudio()
  if (!settings.key.saved) return
  timer = setInterval(async () => {
    level.value = Number(await api.micLevel()) || 0
  }, 120)
})
onBeforeUnmount(stopMeter)

const openPanel = (tab) => {
  visible.value = false
  settings.openPanel(tab)
}
</script>

<template>
  <ElPopover
    v-model:visible="visible"
    trigger="click"
    placement="bottom-end"
    :width="320"
    :show-arrow="false"
    :offset="6"
    popper-class="ely-quick"
  >
    <template #reference>
      <button
        type="button"
        class="gear"
        :aria-label="t('settings.quick.menu')"
        :title="t('settings.quick.menu')"
        aria-haspopup="dialog"
        :aria-expanded="visible"
      >
        <AppIcon
          icon="ri:settings-3-line"
          size="18"
        />
      </button>
    </template>

    <div
      class="quick"
      role="dialog"
      :aria-label="t('settings.quick.menu')"
    >
      <p class="label">{{ t('settings.quick.theme') }}</p>
      <SegmentedControl
        v-model="theme"
        :options="themes"
        :label="t('settings.quick.theme')"
        size="small"
      />

      <p class="label">{{ t('settings.quick.language') }}</p>
      <div
        :class="{ busy: settings.switchingLanguage }"
        :aria-busy="settings.switchingLanguage"
      >
        <SegmentedControl
          v-model="language"
          :options="languages"
          :label="t('settings.quick.language')"
          size="small"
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
        {{ t('settings.quick.switching') }}
      </p>
      <p
        v-else-if="voiceMismatch"
        class="note warn"
      >
        {{ t('settings.quick.voiceMismatch') }}
        <button
          type="button"
          class="link"
          @click="openPanel('voice')"
        >
          {{ t('settings.quick.chooseVoice') }}
        </button>
      </p>

      <p class="label">{{ t('settings.quick.audio') }}</p>
      <div
        class="audio"
        :class="{ busy: settings.audio.saving }"
      >
        <label class="field">
          <span>{{ t('settings.quick.mic') }}</span>
          <select
            v-model="mic"
            class="select"
            :aria-label="t('settings.quick.mic')"
            :disabled="settings.audio.saving"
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
          :aria-label="t('settings.quick.level')"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="Math.round(level * 100)"
        >
          <i :style="{ transform: `scaleX(${level})` }" />
        </div>
        <p
          v-if="settings.audio.missing.mic"
          class="note warn"
        >
          {{ t('settings.quick.missingMic') }}
        </p>

        <label class="field">
          <span>{{ t('settings.quick.speaker') }}</span>
          <select
            v-model="speaker"
            class="select"
            :aria-label="t('settings.quick.speaker')"
            :disabled="settings.audio.saving"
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
          {{ t('settings.quick.missingSpeaker') }}
        </p>

        <label class="toggle">
          <ElSwitch
            v-model="halfDuplex"
            size="small"
          />
          <span>{{ t('settings.quick.halfDuplex') }}</span>
        </label>
        <p class="hint">{{ t('settings.quick.halfDuplexHint') }}</p>
      </div>

      <hr />
      <button
        type="button"
        class="item"
        @click="openPanel()"
      >
        <AppIcon icon="ri:settings-3-line" />
        {{ t('settings.quick.assistant') }}
      </button>
    </div>
  </ElPopover>
</template>

<style scoped>
.gear {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  border: 1px solid transparent;
  background: none;
  color: var(--ely-ink-2);
  cursor: pointer;
}
.gear:hover,
.gear:focus-visible,
.gear[aria-expanded='true'] {
  color: var(--ely-ink);
  border-color: var(--ely-line-2);
  background: var(--ely-raised);
}
.quick {
  color: var(--ely-ink);
}
.label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ely-ink-2);
  margin: 10px 0 6px;
}
.label:first-child {
  margin-top: 0;
}
.busy {
  opacity: 0.6;
  pointer-events: none;
}
.note {
  font-size: 12px;
  color: var(--ely-ink-3);
  margin: 8px 0 0;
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
hr {
  border: 0;
  border-top: 1px solid var(--ely-line);
  margin: 12px -12px 6px;
}
.item {
  width: calc(100% + 12px);
  margin: 0 -6px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 6px;
  border: 0;
  border-radius: 8px;
  background: none;
  font: inherit;
  font-size: 13px;
  color: var(--ely-ink);
  cursor: pointer;
  text-align: left;
}
.item:hover,
.item:focus-visible {
  background: var(--ely-hover);
}
.audio {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.field {
  display: grid;
  grid-template-columns: 82px 1fr;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ely-ink-2);
}
.select {
  min-width: 0;
  width: 100%;
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--ely-line-2);
  border-radius: 8px;
  background: var(--ely-raised);
  color: var(--ely-ink);
  font: inherit;
  font-size: 12.5px;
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
  margin-left: 90px;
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
.toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  margin-top: 4px;
  cursor: pointer;
}
.hint {
  font-size: 11.5px;
  color: var(--ely-ink-3);
  margin: 0;
  line-height: 1.4;
}
.audio .note {
  margin: 0;
}
</style>

<style>
.ely-quick.el-popper {
  background: var(--ely-surface);
  border: 1px solid var(--ely-line-2);
  border-radius: 12px;
  padding: 12px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.3);
}
</style>
