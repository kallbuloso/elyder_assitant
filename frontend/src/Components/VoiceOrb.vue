<script setup>
// O núcleo do HUD, compacto: reage ao nível real do áudio e muda de cor por estado.
const chat = useChatStore()
const { t } = useI18n()
const canvas = ref(null)
const reduce = usePreferredReducedMotion()
defineEmits(['toggle'])

const RING = { listening: 'rgba(140,245,232,.9)', thinking: 'rgba(255,217,168,.9)', speaking: 'rgba(242,163,127,.8)' }
let lv = 0
let rot = 0

useRafFn(() => {
  const el = canvas.value
  if (!el) return
  const x = el.getContext('2d')
  const s = chat.voice
  const off = chat.connection !== 'connected'
  const target = s === 'listening' || s === 'speaking' ? 0.08 + chat.level * 0.9 : s === 'thinking' ? 0.2 : 0.05
  lv += (target - lv) * 0.18
  if (reduce.value !== 'reduce') rot += s === 'thinking' ? 0.06 : 0.01

  const c = 68
  x.clearRect(0, 0, 136, 136)
  const R = 24 * (1 + lv * 0.18)
  const halo = x.createRadialGradient(c, c, R * 0.6, c, c, R * 2.6)
  halo.addColorStop(0, `rgba(40,160,150,${(off ? 0.1 : 0.25) + lv * 0.35})`)
  halo.addColorStop(1, 'rgba(40,160,150,0)')
  x.fillStyle = halo
  x.beginPath()
  x.arc(c, c, R * 2.6, 0, Math.PI * 2)
  x.fill()

  const warm = s === 'speaking' ? 0.55 : off ? 0.15 : 0.35
  const g = x.createRadialGradient(c - R * 0.2, c - R * 0.25, 2, c, c, R)
  g.addColorStop(0, off ? '#b9c6c7' : '#fff3ea')
  g.addColorStop(warm * 0.6, off ? '#7f9496' : '#ffc6a6')
  g.addColorStop(Math.min(0.9, warm + 0.35), off ? '#3e5a5c' : '#1f9a92')
  g.addColorStop(1, '#0c4a47')
  x.fillStyle = g
  x.beginPath()
  x.arc(c, c, R, 0, Math.PI * 2)
  x.fill()

  x.save()
  x.translate(c, c)
  x.rotate(rot)
  x.setLineDash([6, 5])
  x.lineWidth = 1.5
  x.strokeStyle = RING[s] || 'rgba(110,210,200,.35)'
  x.beginPath()
  x.arc(0, 0, R + 7, 0, Math.PI * 2)
  x.stroke()
  x.restore()
})
</script>

<template>
  <button
    type="button"
    class="orb"
    :aria-label="t('composer.mic')"
    :aria-pressed="chat.micOn"
    :title="t('composer.micTitle')"
    :disabled="chat.blocked"
    @click="$emit('toggle')"
  >
    <canvas
      ref="canvas"
      width="136"
      height="136"
    />
    <AppIcon
      :icon="chat.micOn ? 'ri:mic-line' : 'ri:mic-off-line'"
      size="18"
      class="icon"
    />
  </button>
</template>

<style scoped>
.orb {
  position: relative;
  width: 48px;
  height: 48px;
  flex: none;
  border-radius: 50%;
  border: 0;
  padding: 0;
  cursor: pointer;
  background: transparent;
  display: grid;
  place-items: center;
}
.orb:disabled {
  cursor: not-allowed;
}
.orb:focus-visible {
  outline: 2px solid var(--ely-peach);
  outline-offset: 4px;
}
canvas {
  position: absolute;
  inset: -10px;
  width: 68px;
  height: 68px;
  pointer-events: none;
}
.icon {
  position: relative;
  color: #0b1214;
}
</style>
