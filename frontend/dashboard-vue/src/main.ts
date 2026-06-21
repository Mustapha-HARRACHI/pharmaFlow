import './assets/css/main.css'

import { createApp } from 'vue'
import type { RouteRecordRaw } from 'vue-router'
import { createRouter, createWebHistory } from 'vue-router'
import { routes, handleHotUpdate } from 'vue-router/auto-routes'
import { setupLayouts } from 'virtual:generated-layouts'
import { createHead } from '@unhead/vue/client'
import ui from '@nuxt/ui/vue-plugin'

import App from './App.vue'
import {
  AUTH_UNAUTHORIZED_EVENT,
  useAuth
} from './composables/useAuth'

const app = createApp(App)
const auth = useAuth()

const head = createHead()
const router = createRouter({
  routes: setupLayouts(routes as RouteRecordRaw[]),
  history: createWebHistory()
})

router.beforeEach(async (to) => {
  await auth.initializeAuth()

  if (to.path === '/login') {
    return auth.isAuthenticated.value ? '/' : true
  }

  return auth.isAuthenticated.value
    ? true
    : {
        path: '/login',
        query: to.fullPath === '/' ? undefined : { redirect: to.fullPath }
      }
})

window.addEventListener(AUTH_UNAUTHORIZED_EVENT, () => {
  if (router.currentRoute.value.path !== '/login') {
    void router.replace('/login')
  }
})

app.use(head)
app.use(router)
app.use(ui)

app.mount('#app')

// This will update routes at runtime without reloading the page
if (import.meta.hot) {
  handleHotUpdate(router)
}
