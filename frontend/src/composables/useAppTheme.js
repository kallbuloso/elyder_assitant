/**
 * Liga o tema das configurações à classe `dark` do <html> (Element Plus e tokens do Elyder).
 * Em "system", acompanha o tema do Windows e muda junto com ele.
 */
export const useAppTheme = () => {
  const settings = useSettingsStore()
  const prefersDark = usePreferredDark()
  const dark = computed(() => (settings.applied.theme === 'system' ? prefersDark.value : settings.applied.theme !== 'light'))
  watchEffect(() => {
    document.documentElement.classList.toggle('dark', dark.value)
    document.documentElement.style.colorScheme = dark.value ? 'dark' : 'light'
  })
  return { dark }
}
