import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import AutoImport from 'unplugin-auto-import/vite'
import IconsResolver from 'unplugin-icons/resolver'
import Icons from 'unplugin-icons/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import Components from 'unplugin-vue-components/vite'
import { defineConfig } from 'vite'

// Convenções do breeze-element-plus, sem Laravel/Inertia (ADR 0002).
export default defineConfig({
  // caminhos relativos: o pywebview serve dist/ pelo servidor interno dele
  base: './',
  plugins: [
    vue(),
    AutoImport({
      resolvers: [ElementPlusResolver()],
      imports: ['vue', 'pinia', '@vueuse/core', { 'vue-i18n': ['useI18n'] }],
      dirs: ['./src/composables', './src/Stores'],
      vueTemplate: true,
      dts: false
    }),
    Components({
      dirs: ['./src/Components'],
      extensions: ['vue'],
      deep: true,
      // ícones empacotados no build (offline): <IRiMicLine />
      resolvers: [ElementPlusResolver({ importStyle: 'css' }), IconsResolver({ prefix: 'i', enabledCollections: ['ri'] })],
      dts: false
    }),
    Icons({ compiler: 'vue3', autoInstall: false })
  ],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) }
  },
  server: { port: 5173, strictPort: true },
  build: { outDir: 'dist', emptyOutDir: true, chunkSizeWarningLimit: 900 },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.js'],
    // componentes montados nos testes importam o CSS do Element Plus
    server: { deps: { inline: ['element-plus'] } }
  }
})
