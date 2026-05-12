<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getArticle, type Article } from '../../services/articlesApi'

const route = useRoute('/articles/[id]')
const router = useRouter()
const toast = useToast()

const isLoading = ref(true)
const article = ref<Article | null>(null)
const articleId = computed(() => Number(route.params.id))

function displayValue(value: unknown): string {
  if (value == null || value === '') return '-'
  return String(value)
}

function formatDate(value: string | null): string {
  if (!value) return '-'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleDateString()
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
    article.value = await getArticle(articleId.value)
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

onMounted(async () => {
  await loadArticle()
})
</script>

<template>
  <UDashboardPanel id="article-view">
    <template #header>
      <UDashboardNavbar title="View Article">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UButton
              label="Back"
              color="neutral"
              variant="outline"
              icon="i-lucide-arrow-left"
              @click="router.push('/articles')"
            />
            <UButton
              v-if="article"
              label="Edit"
              icon="i-lucide-pencil"
              @click="router.push(`/articles/${article.id}/edit`)"
            />
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <UCard>
        <template #header>
          <h2 class="text-base font-semibold text-highlighted">Article Details</h2>
        </template>

        <div v-if="isLoading" class="space-y-3">
          <USkeleton class="h-10 w-full" />
          <USkeleton class="h-10 w-full" />
          <USkeleton class="h-10 w-full" />
        </div>

        <div v-else-if="article" class="grid gap-4 md:grid-cols-2">
          <div class="space-y-1">
            <p class="text-xs text-dimmed">HIS Id</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.his_article_id) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Name</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.name) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Family Code</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.family_code) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Batch</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.lot) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Date permp</p>
            <p class="text-sm text-highlighted">{{ formatDate(article.date_permp) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Date 1er entree</p>
            <p class="text-sm text-highlighted">{{ formatDate(article.date_1er_entree) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Stock</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.stock) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Pareto</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.pareto_classification) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">ATC</p>
            <p class="text-sm text-highlighted">{{ displayValue(article.atc) }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Cold Chain</p>
            <p class="text-sm text-highlighted">{{ article.cold_chain ? 'Yes' : 'No' }}</p>
          </div>
          <div class="space-y-1">
            <p class="text-xs text-dimmed">Status</p>
            <p class="text-sm text-highlighted">{{ article.is_active ? 'Active' : 'Inactive' }}</p>
          </div>
        </div>
      </UCard>
    </template>
  </UDashboardPanel>
</template>
