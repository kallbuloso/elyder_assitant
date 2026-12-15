<script setup>
import { LANGUAGE_NAMES } from '@/locales/i18n'
import { filterVoices, voiceFits } from '@/Stores/settings'

const settings = useSettingsStore()
const { t, te } = useI18n()
const { notify } = useToast()
const list = ref(null)

const entry = computed(() => settings.voices[settings.draft.language] || { items: [], loading: true, error: '', stale: false })
const filtered = computed(() => filterVoices(entry.value.items, settings.filter))
const native = computed(() => filtered.value.filter((v) => !v.classic))
const classic = computed(() => filtered.value.filter((v) => v.classic))
const langName = computed(() => LANGUAGE_NAMES[settings.draft.language])
const showDefault = computed(() => !settings.filter.q && !settings.filter.gender && !settings.filter.pitch)

// voz escolhida que não está na lista deste idioma (veio de outro idioma)
const foreign = computed(() => {
  const id = settings.draft.voice
  if (!id || voiceFits(id, settings.draft.language)) return null
  for (const e of Object.values(settings.voices)) {
    const v = e.items.find((x) => x.id === id)
    if (v) return v
  }
  return { id, name: id, gender: '', pitch: '', context: '', description: '', classic: false }
})

const genders = computed(() => [
  { value: '', label: t('settings.voice.all') },
  { value: 'female', label: t('settings.voice.female') },
  { value: 'male', label: t('settings.voice.male') }
])
const pitches = computed(() => [
  { value: '', label: t('settings.voice.anyPitch') },
  { value: 'low', label: t('settings.voice.pitch.low') },
  { value: 'medium', label: t('settings.voice.pitch.medium') },
  { value: 'high', label: t('settings.voice.pitch.high') }
])

const tags = (v) =>
  [
    v.gender && te(`settings.voice.gender.${v.gender}`) ? t(`settings.voice.gender.${v.gender}`) : '',
    v.pitch && te(`settings.voice.pitch.${v.pitch}`) ? t(`settings.voice.pitch.${v.pitch}`) : '',
    v.context && te(`settings.voice.context.${v.context}`) ? t(`settings.voice.context.${v.context}`) : ''
  ]
    .filter(Boolean)
    .join(' · ')

// a descrição vem da API só em inglês; aparece na linha nos dois idiomas
const inlineDescription = true
const nativeModelName = computed(() => settings.nativeModel?.name || 'Gemini 4 Live')
const useNativeModel = () => {
  if (settings.nativeModel) settings.draft.model = settings.nativeModel.id
}

let audio = null
const stop = () => {
  audio?.pause()
  audio = null
  settings.sample = { id: '', state: '' }
}
const play = async (v) => {
  if (settings.sample.id === v.id) return stop()
  stop()
  try {
    const url = await settings.fetchSample(v.id)
    if (!url) return
    audio = new Audio(url)
    audio.addEventListener('ended', stop)
    await audio.play()
  } catch (e) {
    stop()
    notify({ type: 'error', text: String(e.message || e) })
  }
}
onBeforeUnmount(stop)

const choose = (id) => (settings.draft.voice = id)
const showNative = () => {
  settings.filter = { q: '', gender: '', pitch: '' }
  list.value?.scrollTo({ top: 0 })
  const first = entry.value.items.find((v) => !v.classic)
  if (first && settings.nativeOk) choose(first.id)
}
</script>

<template>
  <div class="picker">
    <div
      v-if="settings.voiceMismatch"
      class="warn"
      role="status"
    >
      <AppIcon icon="ri:alert-line" />
      <span>
        {{ t('settings.voice.mismatch') }}
        <button
          type="button"
          class="link"
          @click="showNative"
        >
          {{ t('settings.voice.showNative') }}
        </button>
      </span>
    </div>

    <div
      v-if="settings.voiceUnsupported"
      class="warn"
      role="status"
    >
      <AppIcon icon="ri:alert-line" />
      <span>
        {{ t('settings.voice.unsupported', { model: nativeModelName }) }}
        <button
          v-if="settings.nativeModel"
          type="button"
          class="link"
          @click="useNativeModel"
        >
          {{ t('settings.voice.useModel', { model: nativeModelName }) }}
        </button>
      </span>
    </div>

    <div class="filters">
      <ElInput
        v-model="settings.filter.q"
        :placeholder="t('settings.voice.search')"
        :aria-label="t('settings.voice.search')"
        clearable
        class="search"
      />
      <SegmentedControl
        v-model="settings.filter.gender"
        :options="genders"
        size="small"
      />
      <SegmentedControl
        v-model="settings.filter.pitch"
        :options="pitches"
        size="small"
      />
    </div>

    <p
      v-if="entry.stale"
      class="note"
    >
      {{ t('settings.stale') }}
    </p>
    <p
      v-if="entry.error"
      class="note error"
    >
      {{ entry.error }}
      <button
        type="button"
        class="link"
        @click="settings.loadVoices(settings.draft.language, true)"
      >
        {{ t('settings.retry') }}
      </button>
    </p>

    <div
      ref="list"
      class="list"
      role="radiogroup"
      :aria-label="t('settings.voice.title')"
      :aria-busy="entry.loading"
    >
      <p
        v-if="entry.loading && !entry.items.length"
        class="note"
      >
        {{ t('settings.voice.loading') }}
      </p>

      <template v-if="foreign">
        <div class="group">{{ t('settings.voice.other') }}</div>
        <VoiceRow
          :voice="foreign"
          :tags="tags(foreign)"
          :inline-description="inlineDescription"
          @choose="choose"
          @play="play"
        />
      </template>

      <template v-if="native.length">
        <div class="group">{{ t('settings.voice.native', { lang: langName }) }}</div>
        <p
          v-if="!settings.nativeOk"
          class="note needs"
        >
          {{ t('settings.voice.nativeNeeds', { model: nativeModelName }) }}
          <button
            v-if="settings.nativeModel"
            type="button"
            class="link"
            @click="useNativeModel"
          >
            {{ t('settings.voice.useModel', { model: nativeModelName }) }}
          </button>
        </p>
        <VoiceRow
          v-for="v in native"
          :key="v.id"
          :voice="v"
          :tags="tags(v)"
          :disabled="!settings.nativeOk"
          :inline-description="inlineDescription"
          @choose="choose"
          @play="play"
        />
      </template>

      <template v-if="classic.length || showDefault">
        <div class="group">{{ t('settings.voice.classic') }}</div>
        <VoiceRow
          v-if="showDefault"
          :voice="{ id: '', name: t('settings.voice.default'), description: t('settings.voice.defaultDesc') }"
          tags=""
          inline-description
          playable="false"
          @choose="choose"
        />
        <VoiceRow
          v-for="v in classic"
          :key="v.id"
          :voice="v"
          :tags="tags(v)"
          :inline-description="inlineDescription"
          @choose="choose"
          @play="play"
        />
      </template>

      <p
        v-if="!entry.loading && !native.length && !classic.length && !foreign"
        class="note"
      >
        {{ t('settings.voice.none') }}
      </p>
    </div>
    <p class="hint">{{ t('settings.voice.hint') }}</p>
  </div>
</template>

<style scoped>
.filters {
  display: grid;
  grid-template-columns: 1fr 1.3fr;
  gap: 8px;
  margin-bottom: 8px;
}
.search {
  grid-column: 1 / -1;
}
.picker {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 2px;
}
.group {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ely-ink-3);
  margin: 10px 0 2px;
}
.group:first-child {
  margin-top: 0;
}
.warn {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  font-size: 12.5px;
  color: var(--ely-amber);
  background: color-mix(in srgb, var(--ely-amber) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--ely-amber) 35%, transparent);
  border-radius: 9px;
  padding: 7px 10px;
  margin-bottom: 12px;
}
.warn :deep(svg) {
  flex: none;
  margin-top: 2px;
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
.note {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  padding: 6px 2px;
  margin: 0;
}
.note.error {
  color: var(--ely-red);
}
.note.needs {
  padding: 0 2px 4px;
}
.hint {
  font-size: 12px;
  color: var(--ely-ink-3);
  margin: 8px 0 0;
}
</style>
