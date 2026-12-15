<script setup>
const props = defineProps({
  voice: { type: Object, required: true },
  tags: { type: String, default: '' },
  inlineDescription: { type: Boolean, default: false },
  playable: { type: [Boolean, String], default: true },
  disabled: { type: Boolean, default: false } // dá para ouvir, não para escolher
})
const emit = defineEmits(['choose', 'play'])
const choose = () => {
  if (!props.disabled) emit('choose', props.voice.id)
}

const settings = useSettingsStore()
const { t } = useI18n()
const selected = computed(() => settings.draft.voice === props.voice.id)
const current = computed(() => settings.applied.voice === props.voice.id)
const canPlay = computed(() => props.playable !== false && props.playable !== 'false' && props.voice.id)
const playState = computed(() => (settings.sample.id === props.voice.id ? settings.sample.state : ''))
</script>

<template>
  <div
    class="voice"
    role="radio"
    tabindex="0"
    :aria-checked="selected"
    :aria-disabled="disabled || undefined"
    :title="inlineDescription ? undefined : voice.description"
    @click="choose"
    @keydown.enter.prevent="choose"
    @keydown.space.prevent="choose"
  >
    <span
      class="radio"
      aria-hidden="true"
    />
    <span class="name">
      {{ voice.name }}
      <span
        v-if="current"
        class="tag cur"
        >{{ t('settings.current') }}</span
      >
    </span>
    <button
      v-if="canPlay"
      type="button"
      class="play"
      :aria-label="`${playState ? t('settings.voice.stop') : t('settings.voice.listen')}: ${voice.name}`"
      @click.stop="$emit('play', voice)"
    >
      <template v-if="playState === 'loading'">
        <AppIcon
          icon="ri:loader-4-line"
          class="spin"
        />
        {{ t('settings.voice.generating') }}
      </template>
      <template v-else-if="playState === 'playing'">
        <span
          class="wave"
          aria-hidden="true"
          ><i /><i /><i /><i
        /></span>
        {{ t('settings.voice.stop') }}
      </template>
      <template v-else>
        <AppIcon icon="ri:play-fill" />
        {{ t('settings.voice.listen') }}
      </template>
    </button>
    <span
      v-if="tags || inlineDescription"
      class="desc"
    >
      <template v-if="tags">{{ tags }}</template>
      <template v-if="tags && inlineDescription && voice.description"> — </template>
      <span
        v-if="inlineDescription"
        :lang="voice.classic === undefined ? undefined : 'en'"
        >{{ voice.description }}</span
      >
    </span>
  </div>
</template>

<style scoped>
.voice {
  display: grid;
  grid-template-columns: 18px 1fr auto;
  gap: 2px 10px;
  align-items: center;
  padding: 9px 10px;
  border: 1px solid var(--ely-line);
  border-radius: 11px;
  cursor: pointer;
}
.voice:hover {
  background: var(--ely-hover);
}
.voice[aria-disabled='true'] {
  cursor: default;
}
.voice[aria-disabled='true'] .radio,
.voice[aria-disabled='true'] .name,
.voice[aria-disabled='true'] .desc {
  opacity: 0.55;
}
.voice:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: 1px;
}
.voice[aria-checked='true'] {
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
  min-width: 0;
}
.tag {
  font-size: 10.5px;
  font-weight: 500;
  border: 1px solid var(--ely-line-2);
  border-radius: 999px;
  padding: 0 6px;
}
.tag.cur {
  color: var(--ely-teal);
  border-color: var(--ely-teal-2);
}
.desc {
  grid-column: 2 / 4;
  font-size: 12px;
  color: var(--ely-ink-3);
  line-height: 1.4;
}
.play {
  border: 1px solid var(--ely-line-2);
  background: var(--ely-surface);
  border-radius: 8px;
  padding: 3px 9px;
  font: inherit;
  font-size: 12px;
  color: var(--ely-ink-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 84px;
  justify-content: center;
}
.play:hover,
.play:focus-visible {
  color: var(--ely-ink);
  border-color: var(--ely-teal-2);
}
.spin {
  animation: spin 1s linear infinite;
}
.wave {
  display: inline-flex;
  gap: 2px;
  align-items: center;
  height: 12px;
}
.wave i {
  width: 2px;
  background: var(--ely-teal);
  border-radius: 2px;
  animation: wv 0.7s infinite ease-in-out;
}
.wave i:nth-child(2) {
  animation-delay: 0.1s;
}
.wave i:nth-child(3) {
  animation-delay: 0.2s;
}
.wave i:nth-child(4) {
  animation-delay: 0.3s;
}
@keyframes wv {
  0%,
  100% {
    height: 3px;
  }
  50% {
    height: 12px;
  }
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
