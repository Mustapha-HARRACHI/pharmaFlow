import { ref } from 'vue'
import { createSharedComposable } from '@vueuse/core'

import { getDataAvailability } from '../services/dataAvailabilityApi'

const _useDataAvailability = () => {
  const hasArticles = ref(false)
  const hasConsommations = ref(false)

  async function refreshDataAvailability(): Promise<void> {
    try {
      const availability = await getDataAvailability()
      hasArticles.value = availability.has_articles
      hasConsommations.value = availability.has_consommations
    } catch {
      hasArticles.value = false
      hasConsommations.value = false
    }
  }

  return {
    hasArticles,
    hasConsommations,
    refreshDataAvailability
  }
}

export const useDataAvailability = createSharedComposable(_useDataAvailability)
