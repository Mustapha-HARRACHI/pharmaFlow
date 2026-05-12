<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import ArticleForm, { type ArticleFormState } from '../../components/articles/ArticleForm.vue'
import { getArticle, updateArticle, type ArticlePayload } from '../../services/articlesApi'

const route = useRoute('/articles/[id].edit')
const router = useRouter()
const toast = useToast()

const isLoading = ref(true)
const isSaving = ref(false)
const articleId = computed(() => Number(route.params.id))

const state = ref<ArticleFormState>({
  his_article_id: '',
  name: '',
  family_code: '',
  lot: '',
  date_permp: '',
  date_1er_entree: '',
  stock: '',
  pareto_classification: '',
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

function toPayload(formState: ArticleFormState): ArticlePayload {
  const familyCodeText = asText(formState.family_code)
  const stockText = asText(formState.stock)
  const familyCode = familyCodeText ? Number(familyCodeText) : null
  const stock = stockText || null
  return {
    his_article_id: asText(formState.his_article_id),
    name: asText(formState.name),
    family_code: Number.isNaN(familyCode) ? null : familyCode,
    lot: asText(formState.lot) || null,
    date_permp: normalizeDateInput(formState.date_permp),
    date_1er_entree: normalizeDateInput(formState.date_1er_entree),
    stock,
    pareto_classification: formState.pareto_classification || null,
    atc: asText(formState.atc) || null,
    cold_chain: formState.cold_chain,
    is_active: formState.is_active
  }
}

async function loadArticle(): Promise<void> {
  if (!Number.isFinite(articleId.value) || articleId.value <= 0) {
    toast.add({
      title: 'Invalid article',
      description: 'Article ID is invalid.',
      color: 'error'
    })
    await router.push('/articles')
    return
  }

  isLoading.value = true
  try {
    const article = await getArticle(articleId.value)
    state.value = {
      his_article_id: article.his_article_id || '',
      name: article.name || '',
      family_code: article.family_code == null ? '' : String(article.family_code),
      lot: article.lot || '',
      date_permp: article.date_permp || '',
      date_1er_entree: article.date_1er_entree || '',
      stock: article.stock == null ? '' : String(article.stock),
      pareto_classification: article.pareto_classification || 'A',
      atc: article.atc || '',
      cold_chain: Boolean(article.cold_chain),
      is_active: article.is_active
    }
  } catch (error) {
    toast.add({
      title: 'Failed to load article',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
    await router.push('/articles')
  } finally {
    isLoading.value = false
  }
}

async function onSubmit(formState: ArticleFormState): Promise<void> {
  if (!Number.isFinite(articleId.value) || articleId.value <= 0) return
  isSaving.value = true
  try {
    const updated = await updateArticle(articleId.value, toPayload(formState))
    toast.add({
      title: 'Article updated',
      description: `${updated.name} has been saved.`,
      color: 'success'
    })
    await router.push('/articles')
  } catch (error) {
    toast.add({
      title: 'Update failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isSaving.value = false
  }
}

onMounted(async () => {
  await loadArticle()
})
</script>

<template>
  <UDashboardPanel id="article-edit">
    <template #header>
      <UDashboardNavbar title="Edit Article">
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
          <h2 class="text-base font-semibold text-highlighted">Edit Article</h2>
        </template>
        <div v-if="isLoading" class="space-y-3">
          <USkeleton class="h-10 w-full" />
          <USkeleton class="h-10 w-full" />
          <USkeleton class="h-10 w-full" />
        </div>
        <ArticleForm
          v-else
          :initial-state="state"
          :loading="isSaving"
          :show-active="true"
          submit-label="Save Changes"
          @submit="onSubmit"
        />
      </UCard>
    </template>
  </UDashboardPanel>
</template>
