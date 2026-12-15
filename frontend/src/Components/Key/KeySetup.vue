<script setup>
// Primeira abertura sem chave: no lugar da conversa até a chave valer.
const settings = useSettingsStore()
const { t } = useI18n()
const { notify } = useToast()

const saved = (warning) => {
  if (warning) notify({ type: 'warning', title: t('settings.key.title'), text: warning, duration: 10000 })
  else notify({ type: 'success', title: t('settings.appliedTitle'), text: t('settings.setup.ok') })
}
</script>

<template>
  <main class="setup">
    <section
      class="card"
      aria-labelledby="setup-title"
    >
      <span
        class="logo"
        aria-hidden="true"
      />
      <h1 id="setup-title">{{ t('settings.setup.title') }}</h1>
      <p class="text">{{ t('settings.setup.text', { name: settings.displayName }) }}</p>
      <KeyInput
        :label="t('settings.setup.label')"
        @saved="saved"
      />
    </section>
  </main>
</template>

<style scoped>
.setup {
  display: grid;
  place-items: center;
  padding: 24px;
  overflow-y: auto;
}
.card {
  width: min(460px, 100%);
  background: var(--ely-surface);
  border: 1px solid var(--ely-line);
  border-radius: 16px;
  padding: 28px;
}
.logo {
  display: block;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fbe3d4, var(--ely-peach) 45%, var(--ely-teal) 100%);
  margin-bottom: 14px;
}
h1 {
  font-size: 19px;
  font-weight: 600;
  margin: 0 0 6px;
}
.text {
  font-size: 13.5px;
  color: var(--ely-ink-2);
  margin: 0 0 18px;
}
</style>
