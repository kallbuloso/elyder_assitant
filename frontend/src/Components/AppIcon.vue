<script setup>
// Como o AppIcon do breeze-element-plus, mas offline: só ícones empacotados no build.
import IconAlert from '~icons/ri/error-warning-line'
import IconArrow from '~icons/ri/arrow-right-line'
import IconArrowLeft from '~icons/ri/arrow-left-line'
import IconHistory from '~icons/ri/history-line'
import IconArrowDownS from '~icons/ri/arrow-down-s-line'
import IconArrowRightS from '~icons/ri/arrow-right-s-line'
import IconCheck from '~icons/ri/check-line'
import IconCopy from '~icons/ri/file-copy-line'
import IconMic from '~icons/ri/mic-line'
import IconMicOff from '~icons/ri/mic-off-line'
import IconRefresh from '~icons/ri/refresh-line'
import IconAlertTri from '~icons/ri/alert-line'
import IconClose from '~icons/ri/close-line'
import IconContrast from '~icons/ri/contrast-2-line'
import IconDelete from '~icons/ri/delete-bin-line'
import IconGlobal from '~icons/ri/global-line'
import IconLoader from '~icons/ri/loader-4-line'
import IconMoon from '~icons/ri/moon-line'
import IconPlug from '~icons/ri/plug-line'
import IconPlay from '~icons/ri/play-fill'
import IconSettings from '~icons/ri/settings-3-line'
import IconShield from '~icons/ri/shield-check-line'
import IconSparkling from '~icons/ri/sparkling-line'
import IconStop from '~icons/ri/stop-fill'
import IconSun from '~icons/ri/sun-line'

const icons = {
  'ri:shield-check-line': IconShield,
  'ri:error-warning-line': IconAlert,
  'ri:arrow-right-line': IconArrow,
  'ri:arrow-left-line': IconArrowLeft,
  'ri:history-line': IconHistory,
  'ri:arrow-down-s-line': IconArrowDownS,
  'ri:arrow-right-s-line': IconArrowRightS,
  'ri:check-line': IconCheck,
  'ri:file-copy-line': IconCopy,
  'ri:mic-line': IconMic,
  'ri:mic-off-line': IconMicOff,
  'ri:refresh-line': IconRefresh,
  'ri:alert-line': IconAlertTri,
  'ri:close-line': IconClose,
  'ri:contrast-2-line': IconContrast,
  'ri:delete-bin-line': IconDelete,
  'ri:global-line': IconGlobal,
  'ri:loader-4-line': IconLoader,
  'ri:moon-line': IconMoon,
  'ri:plug-line': IconPlug,
  'ri:play-fill': IconPlay,
  'ri:settings-3-line': IconSettings,
  'ri:sparkling-line': IconSparkling,
  'ri:stop-fill': IconStop,
  'ri:sun-line': IconSun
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
