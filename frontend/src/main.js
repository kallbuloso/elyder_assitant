import 'element-plus/theme-chalk/dark/css-vars.css'
import './css/app.css'

import { createPinia } from 'pinia'
import { createApp } from 'vue'
import App from './App.vue'
import { installBridge } from './bridge'
import { createAppI18n } from './locales/i18n'

document.documentElement.classList.add('dark')

const pinia = createPinia()
createApp(App).use(pinia).use(createAppI18n()).mount('#app')
installBridge(pinia)
