<script setup>
// Painel do assistente: o que só vale numa sessão nova e por isso pede "Aplicar".
import { LANGUAGE_NAMES } from '@/locales/i18n'

const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()

const TABS = ['identity', 'voice', 'model']
const TAB_KEYS = { identity: ['assistant_name', 'user_name'], voice: ['voice'], model: ['model'] }

// etiqueta "definido no .env" só enquanto o valor não foi mexido nem salvo pela tela
const SOURCE_KEYS = { '.env': 'env', ambiente: 'environment' }
const source = (key) => {
  const s = SOURCE_KEYS[settings.sources[key]]
  return s && settings.draft[key] === settings.applied[key] ? t(`settings.source.${s}`) : ''
}
const isPending = (key) => settings.pending.includes(key)
const tabPending = (tab) => TAB_KEYS[tab].some(isPending)

watch(
  () => settings.open,
  (open) => {
    if (!open || !settings.online) return
    settings.loadModels()
    settings.loadVoices()
  }
)

// setas trocam de aba (padrão de tablist)
const onTabKey = (e) => {
  const i = TABS.indexOf(settings.tab)
  const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : -2
  if (next === -2) return
  settings.tab = TABS[(next + TABS.length) % TABS.length]
  e.currentTarget.querySelector(`#tab-${settings.tab}`)?.focus()
}

const apply = async () => {
  const error = await settings.apply()
  if (error) notify({ type: 'error', title: t('settings.failedTitle'), text: t('settings.failed', { error }), duration: 8000 })
  else notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.applied') })
}
</script>

<template>
  <ElDrawer
    v-model="settings.open"
    direction="rtl"
    size="460px"
    :with-header="false"
    class="ely-settings"
    :aria-label="t('settings.title')"
  >
    <div class="panel">
      <header class="head">
        <h2>{{ t('settings.title') }}</h2>
        <button
          type="button"
          class="x"
          :aria-label="t('settings.close')"
          @click="settings.open = false"
        >
          <AppIcon
            icon="ri:close-line"
            size="18"
          />
        </button>
      </header>
      <div
        class="tabs"
        role="tablist"
        :aria-label="t('settings.title')"
        @keydown="onTabKey"
      >
        <button
          v-for="id in TABS"
          :id="`tab-${id}`"
          :key="id"
          type="button"
          role="tab"
          :aria-selected="settings.tab === id"
          :aria-controls="`panel-${id}`"
          :tabindex="settings.tab === id ? 0 : -1"
          @click="settings.tab = id"
        >
          {{ t(`settings.tabs.${id}`) }}
          <i
            v-if="tabPending(id)"
            class="dot"
          />
        </button>
      </div>

      <div
        :id="`panel-${settings.tab}`"
        class="body"
        :class="settings.tab"
        role="tabpanel"
        :aria-labelledby="`tab-${settings.tab}`"
      >
        <template v-if="settings.tab === 'identity'">
          <p class="sub">{{ t('settings.identity.sub') }}</p>
          <label class="field">
            <span class="label">
              {{ t('settings.identity.assistant') }}
              <span
                v-if="source('assistant_name')"
                class="src"
                >{{ source('assistant_name') }}</span
              >
              <i
                v-if="isPending('assistant_name')"
                class="dot"
              />
            </span>
            <ElInput
              v-model="settings.draft.assistant_name"
              maxlength="40"
              :class="{ invalid: !settings.nameValid }"
            />
            <span
              v-if="!settings.nameValid"
              class="error"
              >{{ t('settings.identity.required') }}</span
            >
          </label>
          <label class="field">
            <span class="label">
              {{ t('settings.identity.user') }}
              <span
                v-if="source('user_name')"
                class="src"
                >{{ source('user_name') }}</span
              >
              <i
                v-if="isPending('user_name')"
                class="dot"
              />
            </span>
            <ElInput
              v-model="settings.draft.user_name"
              maxlength="40"
              :placeholder="t('settings.identity.userPlaceholder')"
            />
          </label>
        </template>

        <template v-else-if="settings.tab === 'voice'">
          <p class="sub">
            {{ t('settings.voice.sub', { lang: LANGUAGE_NAMES[settings.applied.language] }) }}
            <span
              v-if="source('voice')"
              class="src"
              >{{ source('voice') }}</span
            >
          </p>
          <VoicePicker v-if="settings.online" />
          <p
            v-else
            class="sub"
          >
            {{ t('settings.offline') }}
          </p>
        </template>

        <template v-else>
          <p class="sub">
            {{ t('settings.model.sub') }}
            <span
              v-if="source('model')"
              class="src"
              >{{ source('model') }}</span
            >
          </p>
          <ModelPicker v-if="settings.online" />
          <p
            v-else
            class="sub"
          >
            {{ t('settings.offline') }}
          </p>
        </template>
      </div>

      <footer
        class="foot"
        :class="{ dirty: settings.pending.length }"
      >
        <span
          class="msg"
          aria-live="polite"
        >
          {{ settings.pending.length ? t('settings.footer.pending', { n: settings.pending.length }, settings.pending.length) : t('settings.footer.idle') }}
        </span>
        <ElButton
          v-if="settings.pending.length"
          text
          :disabled="settings.applying"
          @click="settings.undo()"
        >
          {{ t('settings.footer.undo') }}
        </ElButton>
        <ElButton
          class="apply"
          :disabled="!settings.pending.length || !settings.nameValid"
          :loading="settings.applying"
          @click="apply"
        >
          {{ settings.applying ? t('settings.footer.applying') : t('settings.footer.apply') }}
        </ElButton>
      </footer>
    </div>
  </ElDrawer>
</template>

<style scoped>
.panel {
  height: 100%;
  display: grid;
  grid-template-rows: auto auto 1fr auto;
  background: var(--ely-surface);
  color: var(--ely-ink);
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 20px 10px;
}
.head h2 {
  font-size: 17px;
  font-weight: 600;
  flex: 1;
  margin: 0;
}
.x {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: 0;
  background: none;
  color: var(--ely-ink-2);
  cursor: pointer;
  display: grid;
  place-items: center;
}
.x:hover,
.x:focus-visible {
  background: var(--ely-raised);
  color: var(--ely-ink);
}
.tabs {
  display: flex;
  gap: 4px;
  padding: 0 20px;
  border-bottom: 1px solid var(--ely-line);
}
.tabs button {
  font: inherit;
  font-size: 13px;
  color: var(--ely-ink-2);
  background: none;
  border: 0;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  padding: 8px 10px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
}
.tabs button:hover {
  color: var(--ely-ink);
}
.tabs button:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: -2px;
  border-radius: 6px 6px 0 0;
}
.tabs button[aria-selected='true'] {
  color: var(--ely-ink);
  font-weight: 600;
  border-bottom-color: var(--ely-teal);
}
.body {
  min-height: 0;
  overflow-y: auto;
  padding: 16px 20px 20px;
}
/* a lista de vozes rola sozinha e ocupa a altura toda */
.body.voice {
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.body.voice > .picker {
  flex: 1;
}
.sub {
  font-size: 12.5px;
  color: var(--ely-ink-3);
  margin: 0 0 14px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.field {
  display: block;
  margin-bottom: 16px;
}
.label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ely-ink-2);
  margin-bottom: 6px;
}
.src {
  font-size: 11px;
  font-weight: 400;
  color: var(--ely-ink-3);
  border: 1px dashed var(--ely-line-2);
  border-radius: 6px;
  padding: 0 6px;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ely-peach);
  display: inline-block;
}
.error {
  display: block;
  font-size: 12px;
  color: var(--ely-red);
  margin-top: 4px;
}
.invalid :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--ely-red) inset;
}
.foot {
  border-top: 1px solid var(--ely-line);
  padding: 12px 20px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.msg {
  flex: 1;
  font-size: 12.5px;
  color: var(--ely-ink-3);
}
.dirty .msg {
  color: var(--ely-ink-2);
}
.apply {
  border: 0;
  background: var(--ely-peach);
  color: var(--ely-peach-ink);
  font-weight: 600;
}
.apply:hover,
.apply:focus-visible {
  background: var(--ely-peach-hover);
  color: var(--ely-peach-ink);
}
.apply.is-disabled,
.apply.is-disabled:hover {
  background: var(--ely-raised);
  color: var(--ely-ink-3);
}
</style>

<style>
/* o ElDrawer é renderizado fora do componente (teleport) */
.ely-settings.el-drawer {
  background: var(--ely-surface);
  box-shadow:
    0 0 0 1px var(--ely-line),
    -24px 0 60px rgba(0, 0, 0, 0.35);
  max-width: 100vw;
}
.ely-settings .el-drawer__body {
  padding: 0;
}
</style>
