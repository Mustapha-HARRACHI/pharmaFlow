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
  AUTH_SESSION_EXPIRED_MESSAGE,
  useAuth
} from './composables/useAuth'
import { getDataAvailability } from './services/dataAvailabilityApi'

const app = createApp(App)
const auth = useAuth()

const head = createHead()
const router = createRouter({
  routes: setupLayouts(routes as RouteRecordRaw[]),
  history: createWebHistory()
})

const IMPORTATION_PATH = '/importation'
const LEGACY_IMPORT_PATH = '/import-export'
const DATA_INDEPENDENT_PATHS = [
  IMPORTATION_PATH,
  LEGACY_IMPORT_PATH,
  '/settings',
  '/profile',
  '/documentation',
  '/docs',
  '/login'
]

async function shouldRedirectToImport(): Promise<boolean> {
  try {
    const availability = await getDataAvailability()
    return !availability.has_articles
  } catch {
    return false
  }
}

function isDataIndependentPath(path: string): boolean {
  return DATA_INDEPENDENT_PATHS.some(allowedPath =>
    path === allowedPath || path.startsWith(`${allowedPath}/`)
  )
}

router.beforeEach(async (to) => {
  await auth.initializeAuth()

  if (to.path === LEGACY_IMPORT_PATH) {
    return IMPORTATION_PATH
  }

  if (to.path === '/login') {
    if (!auth.isAuthenticated.value) return true
    return await shouldRedirectToImport() ? IMPORTATION_PATH : '/'
  }

  if (!auth.isAuthenticated.value) {
    return {
      path: '/login',
      query: to.fullPath === '/' ? undefined : { redirect: to.fullPath }
    }
  }

  if (!isDataIndependentPath(to.path) && await shouldRedirectToImport()) {
    return IMPORTATION_PATH
  }

  return true
})

window.addEventListener(AUTH_UNAUTHORIZED_EVENT, (event) => {
  if (router.currentRoute.value.path !== '/login') {
    const detail = (event as CustomEvent<{ message?: string }>).detail
    void router.replace({
      path: '/login',
      query: detail?.message === AUTH_SESSION_EXPIRED_MESSAGE
        ? { sessionExpired: '1' }
        : undefined
    })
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
