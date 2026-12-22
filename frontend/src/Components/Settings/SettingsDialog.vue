<script setup>
// Janela de Configurações (Slice 07): um item por dono (Global, Assistente), cada um com suas abas
// e o próprio Desfazer/Aplicar. Sair de um item, ou fechar, com mudança pendente pergunta antes.
// Conexões (Slice 08): cada aba testa e salva na hora, sem Desfazer/Aplicar.
import { LANGUAGE_NAMES } from '@/locales/i18n'
import { PAGE_TABS } from '@/Stores/settings'

const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()
const { width, height } = useWindowSize()

const PAGES = [
  { id: 'global', icon: 'ri:global-line' },
  { id: 'assistant', icon: 'ri:sparkling-line' },
  { id: 'connections', icon: 'ri:plug-line' }
]
// janela do app menor que a mínima: as configurações ocupam a tela
const fullscreen = computed(() => width.value < 900 || height.value < 620)

const page = computed(() => settings.page)
const tab = computed(() => settings.tabs[page.value])
const tabIds = computed(() => Object.keys(PAGE_TABS[page.value]))
const pending = computed(() => settings.pendingOf(page.value))
// nomes das abas com mudança, na ordem das abas ("Tema, Áudio")
const pendingTabs = (p) =>
  Object.keys(PAGE_TABS[p])
    .filter((id) => settings.tabPending(p, id))
    .map((id) => t(`settings.tabs.${id}`))
const pageLabel = (p) => t(`settings.pages.${p}`)
const reconnects = computed(() => page.value === 'assistant' || pending.value.includes('language'))
const canApply = computed(() => pending.value.length && (page.value !== 'assistant' || settings.nameValid))

watch(
  () => settings.open,
  (open) => {
    if (!open) return
    settings.loadAudio()
    if (!settings.online) return
    settings.loadModels()
    settings.loadVoices()
  }
)

// ---- aplicar ----
const applyPage = async (p = page.value) => {
  if (!canApply.value) return false // nome vazio: fica para corrigir
  if (p === 'global') {
    const { error, step } = await settings.applyGlobal()
    if (error) {
      notify({ type: 'error', title: t('settings.failedTitle'), text: t('settings.failedGlobal', { step: t(`settings.tabs.${step}`), error }), duration: 8000 })
      return false
    }
    notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.appliedGlobal') })
    return true
  }
  const error = await settings.apply()
  if (error) {
    notify({ type: 'error', title: t('settings.failedTitle'), text: t('settings.failed', { error }), duration: 8000 })
    return false
  }
  notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.applied') })
  return true
}

// ---- navegação com a pergunta ----
const { guard, go, requestClose, stay, discard: guardDiscard, applyAndGo: guardApplyNow } = useSettingsNav(() => applyPage())
const guardApply = ref(null)
watch(guard, async (g) => {
  if (!g) return
  await nextTick()
  guardApply.value?.focus()
})

// ---- teclado: setas na barra lateral (↑↓) e nas abas (←→) ----
const onNavKey = (e) => {
  const step = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0
  if (!step) return
  e.preventDefault()
  const i = PAGES.findIndex((p) => p.id === page.value)
  const next = PAGES[(i + step + PAGES.length) % PAGES.length].id
  go(next)
  nextTick(() => e.currentTarget?.querySelector(`#page-${settings.page}`)?.focus())
}
const onTabKey = (e) => {
  const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
  if (!step) return
  const ids = tabIds.value
  const next = ids[(ids.indexOf(tab.value) + step + ids.length) % ids.length]
  settings.tabs[page.value] = next
  nextTick(() => e.currentTarget?.querySelector(`#tab-${next}`)?.focus())
}
</script>

<template>
  <ElDialog
    v-model="settings.open"
    :before-close="requestClose"
    :show-close="false"
    :fullscreen="fullscreen"
    width="1003px"
    align-center
    append-to-body
    class="ely-settings"
    :aria-label="t('settings.title')"
  >
    <template #header>
      <div class="head">
        <h2>{{ t('settings.title') }}</h2>
        <button
          type="button"
          class="x"
          :aria-label="t('settings.close')"
          @click="requestClose(() => (settings.open = false))"
        >
          <AppIcon
            icon="ri:close-line"
            size="18"
          />
        </button>
      </div>
    </template>

    <div
      class="frame"
      :class="{ fullscreen }"
    >
      <nav
        class="nav"
        role="tablist"
        aria-orientation="vertical"
        :aria-label="t('settings.title')"
        @keydown="onNavKey"
      >
        <button
          v-for="p in PAGES"
          :id="`page-${p.id}`"
          :key="p.id"
          type="button"
          role="tab"
          :aria-selected="page === p.id"
          :tabindex="page === p.id ? 0 : -1"
          @click="go(p.id)"
        >
          <AppIcon :icon="p.icon" />
          <span>{{ pageLabel(p.id) }}</span>
          <i
            v-if="settings.pendingOf(p.id).length"
            class="dot"
          />
        </button>
      </nav>

      <section
        class="main"
        role="tabpanel"
        :aria-labelledby="`page-${page}`"
      >
        <div class="title">
          <h3>{{ pageLabel(page) }}</h3>
          <p>{{ t(`settings.pageSub.${page}`) }}</p>
        </div>
        <div
          class="tabs"
          role="tablist"
          :aria-label="pageLabel(page)"
          @keydown="onTabKey"
        >
          <button
            v-for="id in tabIds"
            :id="`tab-${id}`"
            :key="id"
            type="button"
            role="tab"
            :aria-selected="tab === id"
            :aria-controls="`panel-${id}`"
            :tabindex="tab === id ? 0 : -1"
            @click="settings.tabs[page] = id"
          >
            {{ t(`settings.tabs.${id}`) }}
            <i
              v-if="settings.tabPending(page, id)"
              class="dot"
            />
          </button>
        </div>

        <div
          :id="`panel-${tab}`"
          class="body"
          :class="tab"
          role="tabpanel"
          :aria-labelledby="`tab-${tab}`"
        >
          <ThemeSettings v-if="tab === 'theme'" />
          <LanguageSettings
            v-else-if="tab === 'language'"
            @navigate="go"
          />
          <AudioSettings v-else-if="tab === 'audio'" />
          <IdentitySettings v-else-if="tab === 'identity'" />
          <template v-else-if="tab === 'voice'">
            <p class="sub">{{ t('settings.voice.sub', { lang: LANGUAGE_NAMES[settings.applied.language] }) }}</p>
            <VoicePicker v-if="settings.online" />
            <p
              v-else
              class="sub"
            >
              {{ t('settings.offline') }}
            </p>
          </template>
          <template v-else-if="tab === 'model'">
            <p class="sub">{{ t('settings.model.sub') }}</p>
            <ModelPicker v-if="settings.online" />
            <p
              v-else
              class="sub"
            >
              {{ t('settings.offline') }}
            </p>
          </template>
          <template v-else-if="tab === 'conversation'">
            <ClearConversation />
            <ConversationSync @navigate="go" />
          </template>
          <KeyPanel v-else-if="tab === 'key'" />
          <MemorySettings v-else-if="tab === 'memory'" />
        </div>

        <footer
          v-if="page !== 'connections'"
          class="foot"
          :class="{ dirty: pending.length }"
        >
          <span
            class="msg"
            aria-live="polite"
          >
            <template v-if="pending.length">
              {{ t('settings.footer.pending', { n: pending.length, page: pageLabel(page), list: pendingTabs(page).join(', ') }, pending.length) }}
              <template v-if="reconnects">{{ t('settings.footer.reconnects') }}</template>
            </template>
            <template v-else>{{ t('settings.footer.idle', { page: pageLabel(page) }) }}</template>
          </span>
          <template v-if="pending.length">
            <ElButton
              text
              :disabled="settings.applying"
              @click="settings.discard(page)"
            >
              {{ t('settings.footer.undo') }}
            </ElButton>
            <ElButton
              class="apply"
              :disabled="!canApply"
              :loading="settings.applying"
              @click="applyPage()"
            >
              {{ settings.applying ? t('settings.footer.applying') : t('settings.footer.apply') }}
            </ElButton>
          </template>
        </footer>
      </section>

      <div
        v-if="guard"
        class="guard"
      >
        <div
          class="card"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="guard-title"
          aria-describedby="guard-text"
        >
          <p
            id="guard-title"
            class="g-title"
          >
            {{ t('settings.guard.title', { page: pageLabel(page) }) }}
          </p>
          <p
            id="guard-text"
            class="g-text"
          >
            {{ t('settings.guard.text', { list: pendingTabs(page).join(', ') }) }}
          </p>
          <div class="g-actions">
            <ElButton
              text
              @click="stay"
            >
              {{ t('settings.guard.stay') }}
            </ElButton>
            <ElButton
              :disabled="settings.applying"
              @click="guardDiscard"
            >
              {{ t('settings.guard.discard') }}
            </ElButton>
            <button
              ref="guardApply"
              type="button"
              class="el-button apply"
              :disabled="settings.applying || !canApply"
              @click="guardApplyNow"
            >
              {{ settings.applying ? t('settings.footer.applying') : t('settings.guard.apply') }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: 10px;
}
.head h2 {
  flex: 1;
  margin: 0;
  font-size: 16px;
  font-weight: 600;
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
.frame {
  position: relative;
  /* altura: 85% da janela (~730px na janela inicial do app, 1180×860); 58px = cabeçalho.
     largura: 1003px, limitada pelo max-width global abaixo em janelas estreitas */
  height: calc(85vh - 58px);
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  border-top: 1px solid var(--ely-line);
}
.frame.fullscreen {
  height: calc(100vh - 58px);
}
.nav {
  border-right: 1px solid var(--ely-line);
  padding: 10px 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.nav button {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: none;
  font: inherit;
  font-size: 13.5px;
  color: var(--ely-ink-2);
  cursor: pointer;
  text-align: left;
}
.nav button span {
  flex: 1;
}
.nav button:hover {
  background: var(--ely-hover);
  color: var(--ely-ink);
}
.nav button:focus-visible {
  outline: 2px solid var(--ely-teal-2);
  outline-offset: -2px;
}
.nav button[aria-selected='true'] {
  background: var(--ely-raised);
  color: var(--ely-ink);
  font-weight: 600;
}
.main {
  min-width: 0;
  min-height: 0;
  display: grid;
  grid-template-rows: auto auto 1fr auto;
}
.title {
  padding: 14px 22px 8px;
}
.title h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}
.title p {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ely-ink-3);
}
.tabs {
  display: flex;
  gap: 4px;
  padding: 0 22px;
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
  padding: 16px 22px 20px;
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
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ely-peach);
  display: inline-block;
  flex: none;
}
.foot {
  border-top: 1px solid var(--ely-line);
  padding: 10px 22px;
  min-height: 52px;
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
.apply:disabled,
.apply.is-disabled:hover {
  background: var(--ely-raised);
  color: var(--ely-ink-3);
}
.guard {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: grid;
  place-items: center;
  z-index: 2;
}
.card {
  width: min(380px, calc(100% - 32px));
  background: var(--ely-surface);
  border: 1px solid var(--ely-line-2);
  border-radius: 12px;
  padding: 18px 20px 14px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.35);
}
.g-title {
  margin: 0 0 6px;
  font-size: 14.5px;
  font-weight: 600;
}
.g-text {
  margin: 0 0 16px;
  font-size: 13px;
  color: var(--ely-ink-2);
}
.g-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.g-actions .el-button + .el-button {
  margin-left: 0;
}
</style>

<style>
/* o ElDialog é renderizado fora do componente (teleport) */
.ely-settings.el-dialog {
  background: var(--ely-surface);
  color: var(--ely-ink);
  border: 1px solid var(--ely-line-2);
  border-radius: 14px;
  padding: 0;
  max-width: calc(100vw - 40px);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.4);
  overflow: hidden;
}
.ely-settings.el-dialog.is-fullscreen {
  max-width: none;
  border-radius: 0;
}
.ely-settings .el-dialog__header {
  padding: 12px 14px 10px 22px;
  margin: 0;
}
.ely-settings .el-dialog__body {
  padding: 0;
  color: var(--ely-ink);
}
</style>
