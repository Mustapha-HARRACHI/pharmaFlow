<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { DropdownMenuItem } from '@nuxt/ui'

import {
  deactivateArticle,
  listArticles,
  toggleArticleColdChain,
  type ArticleActiveFilter,
  type ArticleColdChainFilter,
  type ArticleFamilyOption,
  type ArticleListItem,
  type ArticleListStats,
  type ArticleSortBy,
  type ArticleSortOrder
} from '../../services/articlesApi'
import { useAuth } from '../../composables/useAuth'
import { canManageArticles } from '../../utils/permissions'

type ColumnKey =
  | 'selection'
  | 'id_article'
  | 'dci'
  | 'nomenclature'
  | 'famille_code'
  | 'atc'
  | 'classe'
  | 'abc_class'
  | 'chaine_froid'
  | 'prix_moy'
  | 'prix_max'
  | 'active'
  | 'actions'

type PaginationItem = number | 'ellipsis-start' | 'ellipsis-end'

const toast = useToast()
const router = useRouter()
const auth = useAuth()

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
const atcFilter = ref('')
const classeFilter = ref('')
const selectedFamilyValue = ref('all')
const sortBy = ref<ArticleSortBy | null>(null)
const sortOrder = ref<ArticleSortOrder>('asc')
const activeFilter = ref<ArticleActiveFilter>('all')
const coldChainFilter = ref<ArticleColdChainFilter>('all')
const selectedIds = ref<Set<number>>(new Set())
const isLoading = ref(false)
const isDeactivating = ref(false)
const togglingColdChainIds = ref<Set<number>>(new Set())
const errorMessage = ref('')
const requestVersion = ref(0)
let searchTimer: ReturnType<typeof setTimeout> | undefined
let isResettingFilters = false
const canWriteArticles = computed(() => canManageArticles(auth.user.value))

const columnLabels: Record<ColumnKey, string> = {
  selection: 'Sélection',
  id_article: 'Id Article',
  dci: 'DCI',
  nomenclature: 'Nomenclature',
  famille_code: 'Famille code',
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
  'selection',
  'id_article',
  'dci',
  'nomenclature',
  'famille_code',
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
  selection: true,
  id_article: false,
  dci: false,
  nomenclature: true,
  famille_code: true,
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
      if (key === 'selection' && !checked) {
        clearSelection()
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
const chainColdValue = computed(() => {
  if (coldChainFilter.value === 'cold') return true
  if (coldChainFilter.value === 'non_cold') return false
  return undefined
})
const isFamilyCodeSortEnabled = computed(() => selectedFamilyValue.value === 'all')
const hasActiveFilters = computed(() =>
  search.value.trim() !== ''
  || atcFilter.value.trim() !== ''
  || classeFilter.value.trim() !== ''
  || selectedFamilyValue.value !== 'all'
  || sortBy.value !== null
  || activeFilter.value !== 'all'
  || coldChainFilter.value !== 'all'
)
const tableColumnCount = computed(() =>
  Math.max(1, columnOrder.filter((key) => visibleColumns.value[key]).length)
)
const paginationItems = computed<PaginationItem[]>(() => {
  const totalPages = pages.value
  const currentPage = page.value
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1)
  }

  const items: PaginationItem[] = [1]
  const start = Math.max(2, currentPage - 1)
  const end = Math.min(totalPages - 1, currentPage + 1)

  if (start > 2) {
    items.push('ellipsis-start')
  }

  for (let pageNumber = start; pageNumber <= end; pageNumber += 1) {
    items.push(pageNumber)
  }

  if (end < totalPages - 1) {
    items.push('ellipsis-end')
  }

  items.push(totalPages)
  return items
})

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
  if (column === 'famille_code' && !isFamilyCodeSortEnabled.value) return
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

function setColdChainFilter(value: ArticleColdChainFilter): void {
  if (coldChainFilter.value === value) return
  coldChainFilter.value = value
  page.value = 1
  void loadArticles()
}

async function resetFilters(): Promise<void> {
  if (searchTimer) clearTimeout(searchTimer)
  isResettingFilters = true
  search.value = ''
  atcFilter.value = ''
  classeFilter.value = ''
  selectedFamilyValue.value = 'all'
  sortBy.value = null
  sortOrder.value = 'asc'
  activeFilter.value = 'all'
  coldChainFilter.value = 'all'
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
      atc: atcFilter.value.trim() || undefined,
      classe: classeFilter.value.trim() || undefined,
      famille_code: familyCode.value,
      chaine_froid: chainColdValue.value,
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
  if (!canWriteArticles.value || !selectedIds.value.size) return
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
  if (!canWriteArticles.value) return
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
  if (!canWriteArticles.value) return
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

async function copyArticle(article: ArticleListItem): Promise<void> {
  const text = [
    'Article PharmaFlow',
    `Id Article: ${article.id_article}`,
    `Nomenclature: ${displayText(article.nomenclature)}`,
    `DCI: ${displayText(article.dci)}`,
    `ATC: ${displayText(article.atc)}`,
    `Classe: ${displayText(article.classe)}`,
    `Famille code: ${article.famille_code}`,
    `Famille: ${displayText(article.famille_label)}`,
    `ABC: ${displayText(article.abc_class)}`,
    `Chaîne froid: ${article.chaine_froid ? 'Oui' : 'Non'}`,
    `Prix moyen: ${formatPrice(article.prix_moy)}`,
    `Prix max: ${formatPrice(article.prix_max)}`,
    `Actif: ${article.active ? 'Oui' : 'Non'}`
  ].join('\n')

  await navigator.clipboard.writeText(text)
  toast.add({
    title: 'Article copié.',
    color: 'success'
  })
}

function rowActions(article: ArticleListItem): DropdownMenuItem[] {
  const items: DropdownMenuItem[] = [
    { type: 'label' as const, label: 'Actions' },
    {
      label: 'Copier article',
      icon: 'i-lucide-copy',
      onSelect() {
        void copyArticle(article)
      }
    }
  ]

  if (!canWriteArticles.value) return items

  items.push(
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
  )

  return items
}

function goToPreviousPage(): void {
  goToPage(page.value - 1)
}

function goToNextPage(): void {
  goToPage(page.value + 1)
}

function goToPage(targetPage: number): void {
  const nextPage = Math.min(Math.max(1, targetPage), pages.value)
  if (nextPage === page.value || isLoading.value) return
  page.value = nextPage
}

watch([search, atcFilter, classeFilter], () => {
  if (isResettingFilters) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void loadArticles()
  }, 250)
})

watch(selectedFamilyValue, () => {
  if (isResettingFilters) return
  if (selectedFamilyValue.value !== 'all' && sortBy.value === 'famille_code') {
    sortBy.value = null
    sortOrder.value = 'asc'
  }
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

onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <UDashboardPanel id="articles">
    <template #header>
      <UDashboardNavbar title="Référentiel articles" class="select-none">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #right>
          <UButton
            v-if="canWriteArticles"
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
          <div class="text-sm text-muted select-none">
            {{ total }} article(s)
          </div>

          <div class="flex flex-wrap items-center gap-2 select-none">
            <UButton
              v-if="isVisible('selection') && selectedCount > 0"
              label="Désactiver"
              color="error"
              variant="subtle"
              icon="i-lucide-trash"
              :disabled="isDeactivating || !canWriteArticles"
              :loading="isDeactivating"
              class="cursor-pointer select-none"
              @click="onBulkDeactivate"
            >
              <template #trailing>
                <UBadge color="neutral" variant="subtle">
                  {{ selectedCount }}
                </UBadge>
              </template>
            </UButton>

            <UButton
              v-if="hasActiveFilters"
              label="Réinitialiser les filtres"
              color="primary"
              variant="solid"
              icon="i-lucide-rotate-ccw"
              class="shrink-0 cursor-pointer select-none"
              @click="resetFilters"
            />

            <USelect
              v-model="selectedFamilyValue"
              :items="familyItems"
              :ui="{ trailingIcon: 'group-data-[state=open]:rotate-180 transition-transform duration-200' }"
              class="select-readable select-none sm:w-80 lg:w-96"
            />

            <UDropdownMenu :items="displayMenuItems" :content="{ align: 'end' }">
              <UButton
                label="Afficher"
                color="neutral"
                variant="outline"
                trailing-icon="i-lucide-sliders-horizontal"
                class="cursor-pointer select-none"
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
                  <th v-if="isVisible('selection')" class="w-14 select-none border-b border-default px-4 py-4">
                    <UCheckbox
                      :model-value="someVisibleSelected ? 'indeterminate' : allVisibleSelected"
                      aria-label="Sélectionner les articles visibles"
                      class="cursor-pointer"
                      @update:model-value="toggleVisibleSelection"
                    />
                  </th>
                  <th v-if="isVisible('id_article')" class="w-28 select-none border-b border-default px-4 py-4 font-semibold">
                    Id Article
                  </th>
                  <th v-if="isVisible('dci')" class="w-44 select-none border-b border-default px-4 py-4 font-semibold">
                    DCI
                  </th>
                  <th v-if="isVisible('nomenclature')" class="w-[24rem] select-none border-b border-default px-4 py-4 font-semibold">
                    <div class="flex flex-nowrap items-center gap-2">
                      <span class="shrink-0">Nomenclature</span>
                      <UInput
                        v-model="search"
                        icon="i-lucide-search"
                        placeholder="Filtrer..."
                        aria-label="Filtrer par nomenclature"
                        class="w-40 min-w-0 font-normal"
                      />
                    </div>
                  </th>
                  <th v-if="isVisible('famille_code')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      v-if="isFamilyCodeSortEnabled"
                      label="Famille code"
                      :icon="sortIcon('famille_code')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 cursor-pointer select-none"
                      @click="onSort('famille_code')"
                    />
                    <span v-else>Famille code</span>
                  </th>
                  <th v-if="isVisible('atc')" class="w-52 select-none border-b border-default px-4 py-4 font-semibold">
                    <div class="flex flex-nowrap items-center gap-2">
                      <span class="shrink-0">ATC</span>
                      <UInput
                        v-model="atcFilter"
                        icon="i-lucide-search"
                        placeholder="Filtrer..."
                        aria-label="Filtrer par ATC"
                        class="w-28 min-w-0 font-normal"
                      />
                    </div>
                  </th>
                  <th v-if="isVisible('classe')" class="w-80 select-none border-b border-default px-4 py-4 font-semibold">
                    <div class="flex flex-nowrap items-center gap-2">
                      <span class="shrink-0">Classe</span>
                      <UInput
                        v-model="classeFilter"
                        icon="i-lucide-search"
                        placeholder="Filtrer..."
                        aria-label="Filtrer par classe thérapeutique"
                        class="w-40 min-w-0 font-normal"
                      />
                    </div>
                  </th>
                  <th v-if="isVisible('abc_class')" class="w-24 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="ABC"
                      :icon="sortIcon('abc')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 cursor-pointer select-none"
                      @click="onSort('abc')"
                    />
                  </th>
                  <th v-if="isVisible('chaine_froid')" class="w-48 select-none border-b border-default px-4 py-4 font-semibold">
                    <span class="inline-flex items-center gap-2">
                      Chaîne Froid
                      <UBadge
                        color="primary"
                        variant="subtle"
                        class="cursor-pointer select-none transition hover:ring-2 hover:ring-primary/30 focus-visible:ring-2 focus-visible:ring-primary/50"
                        :class="coldChainFilter === 'cold' ? 'ring-2 ring-primary/40' : ''"
                        role="button"
                        tabindex="0"
                        title="Afficher les articles chaîne froid"
                        @click="setColdChainFilter('cold')"
                        @keydown.enter="setColdChainFilter('cold')"
                        @keydown.space.prevent="setColdChainFilter('cold')"
                      >
                        {{ stats.cold_chain_count }}
                      </UBadge>
                      <UBadge
                        color="neutral"
                        variant="subtle"
                        class="cursor-pointer select-none transition hover:ring-2 hover:ring-muted/40 focus-visible:ring-2 focus-visible:ring-muted/60"
                        :class="coldChainFilter === 'non_cold' ? 'ring-2 ring-muted/50' : ''"
                        role="button"
                        tabindex="0"
                        title="Afficher les articles sans chaîne froid"
                        @click="setColdChainFilter('non_cold')"
                        @keydown.enter="setColdChainFilter('non_cold')"
                        @keydown.space.prevent="setColdChainFilter('non_cold')"
                      >
                        {{ stats.non_cold_chain_count }}
                      </UBadge>
                    </span>
                  </th>
                  <th v-if="isVisible('prix_moy')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="Prix Moy"
                      :icon="sortIcon('prix_moy')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 cursor-pointer select-none"
                      @click="onSort('prix_moy')"
                    />
                  </th>
                  <th v-if="isVisible('prix_max')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <UButton
                      label="Prix Max"
                      :icon="sortIcon('prix_max')"
                      color="neutral"
                      variant="ghost"
                      class="-mx-2 cursor-pointer select-none"
                      @click="onSort('prix_max')"
                    />
                  </th>
                  <th v-if="isVisible('active')" class="w-36 select-none border-b border-default px-4 py-4 font-semibold">
                    <span class="inline-flex items-center gap-2">
                      Actif
                      <UBadge
                        color="success"
                        variant="subtle"
                        class="cursor-pointer select-none transition hover:ring-2 hover:ring-success/30 focus-visible:ring-2 focus-visible:ring-success/50"
                        :class="activeFilter === 'active' ? 'ring-2 ring-success/40' : ''"
                        role="button"
                        tabindex="0"
                        @click="setActiveFilter('active')"
                        @keydown.enter="setActiveFilter('active')"
                        @keydown.space.prevent="setActiveFilter('active')"
                      >
                        {{ stats.active_count }}
                      </UBadge>
                      <UBadge
                        color="error"
                        variant="subtle"
                        class="cursor-pointer select-none transition hover:ring-2 hover:ring-error/30 focus-visible:ring-2 focus-visible:ring-error/50"
                        :class="activeFilter === 'inactive' ? 'ring-2 ring-error/40' : ''"
                        role="button"
                        tabindex="0"
                        @click="setActiveFilter('inactive')"
                        @keydown.enter="setActiveFilter('inactive')"
                        @keydown.space.prevent="setActiveFilter('inactive')"
                      >
                        {{ stats.inactive_count }}
                      </UBadge>
                    </span>
                  </th>
                  <th v-if="isVisible('actions')" class="w-24 select-none border-b border-default px-4 py-4 pe-8 text-right font-semibold">
                    <span class="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>

              <tbody>
                <tr v-if="isLoading">
                  <td :colspan="tableColumnCount" class="px-4 py-12 text-center text-muted">
                    Chargement des articles...
                  </td>
                </tr>

                <tr v-else-if="articles.length === 0">
                  <td :colspan="tableColumnCount" class="px-4 py-12 text-center text-muted">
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
                  <td v-if="isVisible('selection')" class="border-b border-default px-4 py-4">
                    <UCheckbox
                      v-if="canWriteArticles"
                      :model-value="selectedIds.has(article.id_article)"
                      :aria-label="`Sélectionner ${article.nomenclature}`"
                      class="cursor-pointer"
                      @update:model-value="(value: boolean | 'indeterminate') => toggleRowSelection(article.id_article, value)"
                    />
                  </td>
                  <td v-if="isVisible('id_article')" class="select-text border-b border-default px-4 py-4 font-medium">
                    {{ article.id_article }}
                  </td>
                  <td v-if="isVisible('dci')" class="select-text border-b border-default px-4 py-4">
                    {{ displayText(article.dci) }}
                  </td>
                  <td v-if="isVisible('nomenclature')" class="select-text border-b border-default px-4 py-4 font-medium">
                    <button
                      type="button"
                      class="cursor-pointer rounded-sm text-left text-highlighted underline-offset-4 transition-colors hover:text-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      @click="router.push(`/articles/${article.id_article}`)"
                    >
                      {{ article.nomenclature }}
                    </button>
                  </td>
                  <td v-if="isVisible('famille_code')" class="select-text border-b border-default px-4 py-4">
                    {{ article.famille_code }}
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
                      :disabled="!canWriteArticles"
                      :aria-label="article.chaine_froid ? 'Retirer la chaîne froid' : 'Activer la chaîne froid'"
                      :class="article.chaine_froid ? 'cursor-pointer select-none text-primary hover:text-primary disabled:cursor-not-allowed' : 'cursor-pointer select-none text-muted hover:text-muted disabled:cursor-not-allowed'"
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
                  <td v-if="isVisible('actions')" class="select-none border-b border-default px-4 py-4 pe-8 text-right">
                    <UDropdownMenu :items="rowActions(article)" :content="{ align: 'end' }">
                      <UButton
                        icon="i-lucide-ellipsis-vertical"
                        color="neutral"
                        variant="ghost"
                        aria-label="Actions"
                        class="cursor-pointer"
                      />
                    </UDropdownMenu>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-3 border-t border-default pt-4 select-none">
          <div v-if="isVisible('selection')" class="text-sm text-muted">
            {{ selectedCount }} sélectionné(s) sur {{ total }} article(s).
          </div>
          <div v-else class="text-sm text-muted">
            {{ total }} article(s).
          </div>

          <div class="flex flex-wrap items-center justify-end gap-2">
            <UButton
              label="Première"
              color="neutral"
              variant="outline"
              :disabled="page <= 1 || isLoading"
              @click="goToPage(1)"
            />
            <UButton
              label="Précédent"
              color="neutral"
              variant="outline"
              :disabled="page <= 1 || isLoading"
              @click="goToPreviousPage"
            />
            <template v-for="item in paginationItems" :key="item">
              <span
                v-if="typeof item === 'string'"
                class="px-1 text-sm text-muted"
              >
                ...
              </span>
              <UButton
                v-else
                :label="String(item)"
                color="neutral"
                :variant="item === page ? 'solid' : 'outline'"
                :disabled="isLoading"
                class="min-w-9 justify-center"
                @click="goToPage(item)"
              />
            </template>
            <UButton
              label="Suivant"
              color="neutral"
              variant="outline"
              :disabled="page >= pages || isLoading"
              @click="goToNextPage"
            />
            <UButton
              label="Dernière"
              color="neutral"
              variant="outline"
              :disabled="page >= pages || isLoading"
              @click="goToPage(pages)"
            />
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
