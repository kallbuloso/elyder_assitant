<script setup>
// Como o AppIcon do breeze-element-plus, mas offline: só ícones empacotados no build.
import IconAlert from '~icons/ri/error-warning-line'
import IconArrow from '~icons/ri/arrow-right-line'
import IconCheck from '~icons/ri/check-line'
import IconCopy from '~icons/ri/file-copy-line'
import IconMic from '~icons/ri/mic-line'
import IconMicOff from '~icons/ri/mic-off-line'
import IconRefresh from '~icons/ri/refresh-line'

const icons = {
  'ri:error-warning-line': IconAlert,
  'ri:arrow-right-line': IconArrow,
  'ri:check-line': IconCheck,
  'ri:file-copy-line': IconCopy,
  'ri:mic-line': IconMic,
  'ri:mic-off-line': IconMicOff,
  'ri:refresh-line': IconRefresh
}

const props = defineProps({
  icon: { type: String, required: true },
  size: { type: [String, Number], default: '1em' }
})

const component = computed(() => icons[props.icon])
</script>

<template>
  <component
    :is="component"
    v-if="component"
    :width="size"
    :height="size"
    aria-hidden="true"
  />
</template>
