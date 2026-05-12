<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import ArticleForm, { type ArticleFormState } from '../../components/articles/ArticleForm.vue'
import { createArticle, type ArticlePayload } from '../../services/articlesApi'

const toast = useToast()
const router = useRouter()
const isSaving = ref(false)

const initialState = ref<ArticleFormState>({
  his_article_id: '',
  name: '',
  family_code: '',
  lot: '',
  date_permp: '',
  date_1er_entree: '',
  stock: '',
  pareto_classification: 'A',
  atc: '',
  cold_chain: false,
  is_active: true
})

function asText(value: unknown): string {
  if (value == null) return ''
  return String(value).trim()
}

function normalizeDateInput(value: unknown): string | null {
  if (value instanceof Date && !Number.isNaN(value.getTime())) {
    const year = value.getFullYear()
    const month = String(value.getMonth() + 1).padStart(2, '0')
    const day = String(value.getDate()).padStart(2, '0')
    return `${year}-${month}-${day}`
  }
  const text = asText(value)
  if (!text) return null
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return text
  const compact = text.replace(/\s+/g, '')
  const french = compact.match(/^(\d{2})\/(\d{2})\/(\d{4})$/)
  if (french) {
    const [, day, month, year] = french
    return `${year}-${month}-${day}`
  }
  throw new Error('Invalid date format. Use dd/mm/yyyy or yyyy-mm-dd.')
}

function toPayload(state: ArticleFormState): ArticlePayload {
  const familyCodeText = asText(state.family_code)
  const stockText = asText(state.stock)
  const familyCode = familyCodeText ? Number(familyCodeText) : null
  const stock = stockText || null
  return {
    his_article_id: asText(state.his_article_id),
    name: asText(state.name),
    family_code: Number.isNaN(familyCode) ? null : familyCode,
    lot: asText(state.lot) || null,
    date_permp: normalizeDateInput(state.date_permp),
    date_1er_entree: normalizeDateInput(state.date_1er_entree),
    stock,
    pareto_classification: state.pareto_classification || null,
    atc: asText(state.atc) || null,
    cold_chain: state.cold_chain
  }
}

async function onSubmit(state: ArticleFormState): Promise<void> {
  isSaving.value = true
  try {
    const created = await createArticle(toPayload(state))
    toast.add({
      title: 'Article created',
      description: `${created.name} has been added.`,
      color: 'success'
    })
    await router.push('/articles')
  } catch (error) {
    toast.add({
      title: 'Create failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <UDashboardPanel id="article-new">
    <template #header>
      <UDashboardNavbar title="New Article">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            label="Back to Medications"
            color="neutral"
            variant="outline"
            icon="i-lucide-arrow-left"
            @click="router.push('/medications')"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <UCard>
        <template #header>
          <h2 class="text-base font-semibold text-highlighted">Create Article</h2>
        </template>
        <ArticleForm
          :initial-state="initialState"
          :loading="isSaving"
          submit-label="Save Article"
          @submit="onSubmit"
        />
      </UCard>
    </template>
  </UDashboardPanel>
</template>
