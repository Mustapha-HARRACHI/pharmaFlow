<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { DropdownMenuItem } from '@nuxt/ui'

import {
  deactivateArticle,
  listArticles,
  toggleArticleColdChain,
  type ArticleActiveFilter,
  type ArticleFamilyOption,
  type ArticleListItem,
  type ArticleListStats,
  type ArticleSortBy,
  type ArticleSortOrder
} from '../../services/articlesApi'

type ColumnKey =
  | 'id_article'
  | 'dci'
  | 'nomenclature'
  | 'atc'
  | 'classe'
  | 'abc_class'
  | 'chaine_froid'
  | 'prix_moy'
  | 'prix_max'
  | 'active'
  | 'actions'

const toast = useToast()
const router = useRouter()

const articles = ref<ArticleListItem[]>([])
const families = ref<ArticleFamilyOption[]>([])
const stats = ref<ArticleListStats>({
  total: 0,
  active_count: 0,
  inactive_count: 0,
  cold_chain_count: 0,
  non_cold_chain_count: 0
})
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const pages = ref(1)
const search = ref('')
const selectedFamilyValue = ref('all')
const sortBy = ref<ArticleSortBy | null>(null)
const sortOrder = ref<ArticleSortOrder>('asc')
const activeFilter = ref<ArticleActiveFilter>('all')
const selectedIds = ref<Set<number>>(new Set())
const isLoading = ref(false)
const isDeactivating = ref(false)
const togglingColdChainIds = ref<Set<number>>(new Set())
const errorMessage = ref('')
const requestVersion = ref(0)
let searchTimer: ReturnType<typeof setTimeout> | undefined
let isResettingFilters = false

const columnLabels: Record<ColumnKey, string> = {
  id_article: 'Id Article',
  dci: 'DCI',
  nomenclature: 'Nomenclature',
  atc: 'ATC',
  classe: 'Classe',
  abc_class: 'ABC',
  chaine_froid: 'Chaîne Froid',
  prix_moy: 'Prix Moy',
  prix_max: 'Prix Max',
  active: 'Actif',
  actions: 'Actions'
}

const columnOrder: ColumnKey[] = [
  'id_article',
  'dci',
  'nomenclature',
  'atc',
  'classe',
  'abc_class',
  'chaine_froid',
  'prix_moy',
  'prix_max',
  'active',
  'actions'
]

const visibleColumns = ref<Record<ColumnKey, boolean>>({
  id_article: false,
  dci: false,
  nomenclature: true,
  atc: true,
  classe: true,
  abc_class: true,
  chaine_froid: true,
  prix_moy: true,
  prix_max: true,
  active: true,
  actions: true
})

const familyItems = computed(() => [
  { label: 'Toutes', value: 'all' },
  ...families.value.map((family) => ({
    label: `${family.label} (${family.count})`,
    value: String(family.famille_code)
  }))
])

const displayMenuItems = computed(() =>
  columnOrder.map((key) => ({
    label: columnLabels[key],
    type: 'checkbox' as const,
    checked: visibleColumns.value[key],
    onUpdateChecked(checked: boolean) {
      visibleColumns.value = {
        ...visibleColumns.value,
        [key]: checked
      }
    },
    onSelect(event?: Event) {
      event?.preventDefault()
    }
  }))
)

const visibleArticleIds = computed(() => articles.value.map((article) => article.id_article))
const selectedCount = computed(() => selectedIds.value.size)
const allVisibleSelected = computed(() =>
  visibleArticleIds.value.length > 0
  && visibleArticleIds.value.every((idArticle) => selectedIds.value.has(idArticle))
)
const someVisibleSelected = computed(() =>
  visibleArticleIds.value.some((idArticle) => selectedIds.value.has(idArticle))
  && !allVisibleSelected.value
)
const familyCode = computed(() =>
  selectedFamilyValue.value === 'all' ? undefined : Number(selectedFamilyValue.value)
)
const hasActiveFilters = computed(() =>
  search.value.trim() !== ''
  || selectedFamilyValue.value !== 'all'
  || sortBy.value !== null
  || activeFilter.value !== 'all'
)

function isVisible(column: ColumnKey): boolean {
  return visibleColumns.value[column]
}

function displayText(value: string | null | undefined): string {
  return value?.trim() || '—'
}

function formatPrice(value: number | string | null | undefined): string {
  if (value == null || value === '') return '—'
  const amount = Number(value)
  if (!Number.isFinite(amount)) return String(value).replace('.', ',')
  return new Intl.NumberFormat('fr-FR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  }).format(amount)
}

function abcBadgeColor(value: string | null): 'success' | 'warning' | 'error' | 'neutral' {
  if (value === 'A') return 'success'
  if (value === 'B') return 'warning'
  if (value === 'C') return 'error'
  return 'neutral'
}

function sortIcon(column: ArticleSortBy): string {
  if (sortBy.value !== column) return 'i-lucide-arrow-up-down'
  return sortOrder.value === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function onSort(column: ArticleSortBy): void {
  if (sortBy.value === column) {
    sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = column
    sortOrder.value = 'asc'
  }
  page.value = 1
  void loadArticles()
}

function setActiveFilter(value: ArticleActiveFilter): void {
  if (activeFilter.value === value) return
  activeFilter.value = value
  page.value = 1
  void loadArticles()
}

async function resetFilters(): Promise<void> {
  if (searchTimer) clearTimeout(searchTimer)
  isResettingFilters = true
  search.value = ''
  selectedFamilyValue.value = 'all'
  sortBy.value = null
  sortOrder.value = 'asc'
  activeFilter.value = 'all'
  page.value = 1
  clearSelection()

  await nextTick()
  isResettingFilters = false
  await loadArticles()
}

function toggleRowSelection(idArticle: number, selected: boolean | 'indeterminate'): void {
  const next = new Set(selectedIds.value)
  if (selected) {
    next.add(idArticle)
  } else {
    next.delete(idArticle)
  }
  selectedIds.value = next
}

function toggleVisibleSelection(selected: boolean | 'indeterminate'): void {
  const next = new Set(selectedIds.value)
  if (selected) {
    visibleArticleIds.value.forEach((idArticle) => next.add(idArticle))
  } else {
    visibleArticleIds.value.forEach((idArticle) => next.delete(idArticle))
  }
  selectedIds.value = next
}

function clearSelection(): void {
  selectedIds.value = new Set()
}

async function loadArticles(): Promise<void> {
  const version = requestVersion.value + 1
  requestVersion.value = version
  isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await listArticles({
      search: search.value.trim() || undefined,
      famille_code: familyCode.value,
      page: page.value,
      page_size: pageSize.value,
      sort_by: sortBy.value,
      sort_order: sortOrder.value,
      active_filter: activeFilter.value
    })
    if (version !== requestVersion.value) return

    articles.value = response.items
    families.value = response.families
    stats.value = response.stats
    total.value = response.total
    page.value = response.page
    pageSize.value = response.page_size
    pages.value = Math.max(1, response.pages)
    clearSelection()
  } catch (error) {
    if (version !== requestVersion.value) return
    errorMessage.value = 'Impossible de charger les articles.'
    toast.add({
      title: 'Impossible de charger les articles.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    if (version === requestVersion.value) {
      isLoading.value = false
    }
  }
}

async function onBulkDeactivate(): Promise<void> {
  if (!selectedIds.value.size) return
  isDeactivating.value = true
  try {
    await Promise.all(Array.from(selectedIds.value).map((idArticle) => deactivateArticle(idArticle)))
    toast.add({
      title: 'Articles désactivés avec succès.',
      color: 'success'
    })
    await loadArticles()
  } catch (error) {
    toast.add({
      title: 'Impossible de désactiver les articles.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isDeactivating.value = false
  }
}

async function onDeactivateRow(article: ArticleListItem): Promise<void> {
  try {
    await deactivateArticle(article.id_article)
    toast.add({
      title: 'Article désactivé avec succès.',
      color: 'success'
    })
    await loadArticles()
  } catch (error) {
    toast.add({
      title: 'Impossible de désactiver l’article.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  }
}

async function onToggleColdChain(article: ArticleListItem): Promise<void> {
  if (togglingColdChainIds.value.has(article.id_article)) return
  togglingColdChainIds.value = new Set(togglingColdChainIds.value).add(article.id_article)
  try {
    await toggleArticleColdChain(article)
    await loadArticles()
  } catch (error) {
    toast.add({
      title: 'Impossible de modifier la chaîne froid.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    const next = new Set(togglingColdChainIds.value)
    next.delete(article.id_article)
    togglingColdChainIds.value = next
  }
}

async function copyArticleId(article: ArticleListItem): Promise<void> {
  await navigator.clipboard.writeText(String(article.id_article))
  toast.add({
    title: 'Id Article copié.',
    color: 'success'
  })
}

function rowActions(article: ArticleListItem): DropdownMenuItem[] {
  return [
    { type: 'label' as const, label: 'Actions' },
    {
      label: 'Voir article',
      icon: 'i-lucide-eye',
      onSelect() {
        router.push(`/articles/${article.id_article}`)
      }
    },
    {
      label: 'Copier Id Article',
      icon: 'i-lucide-copy',
      onSelect() {
        void copyArticleId(article)
      }
    },
    {
      label: 'Modifier article',
      icon: 'i-lucide-pencil',
      onSelect() {
        router.push(`/articles/${article.id_article}/edit`)
      }
    },
    { type: 'separator' as const },
    {
      label: 'Désactiver article',
      icon: 'i-lucide-trash',
      color: 'error' as const,
      onSelect() {
        void onDeactivateRow(article)
      }
    }
  ]
}

function goToPreviousPage(): void {
  if (page.value <= 1) return
  page.value -= 1
}

function goToNextPage(): void {
  if (page.value >= pages.value) return
  page.value += 1
}

watch(search, () => {
  if (isResettingFilters) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void loadArticles()
  }, 250)
})

watch(selectedFamilyValue, () => {
  if (isResettingFilters) return
  page.value = 1
  void loadArticles()
})

watch(page, () => {
  if (isResettingFilters) return
  void loadArticles()
})

onMounted(() => {
  void loadArticles()
})
</script>

<template>
  <UDashboardPanel id="articles">
    <template #header>
      <UDashboardNavbar title="Articles" class="select-none">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #right>
          <UButton
            label="Nouvel article"
            icon="i-lucide-plus"
            color="success"
            class="select-none"
            @click="router.push('/articles/new')"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            <UInput
              v-model="search"
              class="min-w-64 flex-1 select-none sm:w-96 sm:flex-none"
              icon="i-lucide-search"
              placeholder="Rechercher par nomenclature..."
            />

            <UButton
              v-if="hasActiveFilters"
              label="Réinitialiser les filtres"
              color="primary"
              variant="solid"
              icon="i-lucide-rotate-ccw"
              class="shrink-0 select-none"
              @click="resetFilters"
            />
          </div>

          <div class="flex flex-wrap items-center gap-2 select-none">
            <UButton
              label="Désactiver"
              color="error"
              variant="subtle"
              icon="i-lucide-trash"
              :disabled="selectedCount === 0 || isDeactivating"
              :loading="isDeactivating"
              class="select-none"
              @click="onBulkDeactivate"
            >
              <template #trailing>
                <UBadge color="neutral" variant="subtle">
                  {{ selectedCount }}
                </UBadge>
              </template>
            </UButton>

            <USelect
              v-model="selectedFamilyValue"
              :items="familyItems"
              :ui="{ trailingIcon: 'group-data-[state=open]:rotate-180 transition-transform duration-200' }"
              class="min-w-48 select-none"
            />

            <UDropdownMenu :items="displayMenuItems" :content="{ align: 'end' }">
              <UButton
                label="Afficher"
                color="neutral"
                variant="outline"
                trailing-icon="i-lucide-sliders-horizontal"
                class="select-none"
              />
            </UDropdownMenu>
          </div>
        </div>

        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          :title="errorMessage"
        />

        <div class="overflow-hidden rounded-lg border border-default bg-default">
          <div class="overflow-x-auto">
            <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
              <thead class="bg-elevated/40">
                <tr class="text-left text-toned">
                  <th class="w-14 select-none border-b border-default px-4 py-4">
                    <UCheckbox
                      :model-value="someVisibleSelected ? 'indeterminate' : allVisibleSelected"
                      aria-label="Sélectionner les articles visibles"
                      @update:model-value="toggleVisibleSelection"
                    />
                  </th>
                  <th v-if="isVisible('id_article')" class="w-28 select-none border-b border-default px-4 py-4 font-semibold">
                    Id Article
                  </th>
                  <th v-if="isVisible('dci')" class="w-44 select-none border-b border-default px-4 py-4 font-semibold">
                    DCI
                  </th>
                  <th v-if="isVisible('nomenclature')" class="min-w-72 select-none border-b border-default px-4 py-4 font-semibold">
                    Nomenclature
                  </th>
                  <th v-if="isVisible('atc')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    ATC
                  </th>
                  <th v-if="isVisible('classe')" class="w-60 select-none border-b border-default px-4 py-4 font-semibold">
                    Classe
                  </th>
                  <th v-if="isVisible('abc_class')" class="w-24 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="ABC"
                      :icon="sortIcon('abc')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 select-none"
                      @click="onSort('abc')"
                    />
                  </th>
                  <th v-if="isVisible('chaine_froid')" class="w-48 select-none border-b border-default px-4 py-4 font-semibold">
                    <span class="inline-flex items-center gap-2">
                      Chaîne Froid
                      <UBadge color="primary" variant="subtle">{{ stats.cold_chain_count }}</UBadge>
                      <UBadge color="neutral" variant="subtle">{{ stats.non_cold_chain_count }}</UBadge>
                    </span>
                  </th>
                  <th v-if="isVisible('prix_moy')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="Prix Moy"
                      :icon="sortIcon('prix_moy')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 select-none"
                      @click="onSort('prix_moy')"
                    />
                  </th>
                  <th v-if="isVisible('prix_max')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="Prix Max"
                      :icon="sortIcon('prix_max')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 select-none"
                      @click="onSort('prix_max')"
                    />
                  </th>
                  <th v-if="isVisible('active')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <span class="inline-flex items-center gap-2">
                      Actif
                      <UBadge
                        color="success"
                        variant="subtle"
                        class="cursor-pointer select-none"
                        :class="activeFilter === 'active' ? 'ring-2 ring-success/40' : ''"
                        role="button"
                        tabindex="0"
                        @click="setActiveFilter('active')"
                        @keydown.enter="setActiveFilter('active')"
                      >
                        {{ stats.active_count }}
                      </UBadge>
                      <UBadge
                        color="error"
                        variant="subtle"
                        class="cursor-pointer select-none"
                        :class="activeFilter === 'inactive' ? 'ring-2 ring-error/40' : ''"
                        role="button"
                        tabindex="0"
                        @click="setActiveFilter('inactive')"
                        @keydown.enter="setActiveFilter('inactive')"
                      >
                        {{ stats.inactive_count }}
                      </UBadge>
                    </span>
                  </th>
                  <th v-if="isVisible('actions')" class="w-24 select-none border-b border-default px-4 py-4 text-right font-semibold">
                    Actions
                  </th>
                </tr>
              </thead>

              <tbody>
                <tr v-if="isLoading">
                  <td :colspan="12" class="px-4 py-12 text-center text-muted">
                    Chargement des articles...
                  </td>
                </tr>

                <tr v-else-if="articles.length === 0">
                  <td :colspan="12" class="px-4 py-12 text-center text-muted">
                    Aucun article trouvé.
                  </td>
                </tr>

                <tr
                  v-for="article in articles"
                  v-else
                  :key="article.id_article"
                  class="transition-colors hover:bg-elevated/30"
                  :class="{ 'text-muted': !article.active }"
                >
                  <td class="border-b border-default px-4 py-4">
                    <UCheckbox
                      :model-value="selectedIds.has(article.id_article)"
                      :aria-label="`Sélectionner ${article.nomenclature}`"
                      @update:model-value="(value: boolean | 'indeterminate') => toggleRowSelection(article.id_article, value)"
                    />
                  </td>
                  <td v-if="isVisible('id_article')" class="select-text border-b border-default px-4 py-4 font-medium">
                    {{ article.id_article }}
                  </td>
                  <td v-if="isVisible('dci')" class="select-text border-b border-default px-4 py-4">
                    {{ displayText(article.dci) }}
                  </td>
                  <td v-if="isVisible('nomenclature')" class="select-text border-b border-default px-4 py-4 font-medium text-highlighted">
                    {{ article.nomenclature }}
                  </td>
                  <td v-if="isVisible('atc')" class="select-text border-b border-default px-4 py-4">
                    {{ displayText(article.atc) }}
                  </td>
                  <td v-if="isVisible('classe')" class="select-text border-b border-default px-4 py-4">
                    {{ displayText(article.classe) }}
                  </td>
                  <td v-if="isVisible('abc_class')" class="border-b border-default px-4 py-4">
                    <UBadge :color="abcBadgeColor(article.abc_class)" variant="subtle" class="min-w-8 select-none justify-center">
                      {{ displayText(article.abc_class) }}
                    </UBadge>
                  </td>
                  <td v-if="isVisible('chaine_froid')" class="border-b border-default px-4 py-4">
                    <UButton
                      :icon="article.chaine_froid ? 'i-lucide-snowflake' : 'i-lucide-snowflake'"
                      color="neutral"
                      variant="ghost"
                      :loading="togglingColdChainIds.has(article.id_article)"
                      :aria-label="article.chaine_froid ? 'Retirer la chaîne froid' : 'Activer la chaîne froid'"
                      :class="article.chaine_froid ? 'select-none text-primary hover:text-primary' : 'select-none text-muted hover:text-muted'"
                      @click="onToggleColdChain(article)"
                    />
                  </td>
                  <td v-if="isVisible('prix_moy')" class="border-b border-default px-4 py-4">
                    {{ formatPrice(article.prix_moy) }}
                  </td>
                  <td v-if="isVisible('prix_max')" class="border-b border-default px-4 py-4">
                    {{ formatPrice(article.prix_max) }}
                  </td>
                  <td v-if="isVisible('active')" class="select-none border-b border-default px-4 py-4">
                    <span
                      class="inline-flex size-3 rounded-full"
                      :class="article.active ? 'bg-success' : 'bg-error'"
                      :aria-label="article.active ? 'Actif' : 'Inactif'"
                    />
                  </td>
                  <td v-if="isVisible('actions')" class="select-none border-b border-default px-4 py-4 text-right">
                    <UDropdownMenu :items="rowActions(article)" :content="{ align: 'end' }">
                      <UButton
                        icon="i-lucide-ellipsis-vertical"
                        color="neutral"
                        variant="ghost"
                        aria-label="Actions"
                      />
                    </UDropdownMenu>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-3 border-t border-default pt-4 select-none">
          <div class="text-sm text-muted">
            {{ selectedCount }} sélectionné(s) sur {{ total }} article(s).
          </div>

          <div class="flex items-center gap-3">
            <UButton
              label="Précédent"
              color="neutral"
              variant="outline"
              :disabled="page <= 1 || isLoading"
              @click="goToPreviousPage"
            />
            <span class="text-sm text-toned">Page {{ page }} / {{ pages }}</span>
            <UButton
              label="Suivant"
              color="neutral"
              variant="outline"
              :disabled="page >= pages || isLoading"
              @click="goToNextPage"
            />
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
