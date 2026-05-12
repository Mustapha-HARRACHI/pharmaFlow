<script setup lang="ts">
import { computed, h, onMounted, reactive, ref, resolveComponent, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { TableColumn } from '@nuxt/ui'
import type { Row } from '@tanstack/table-core'
import type { Article } from '../../services/articlesApi'
import {
  deactivateArticle,
  listArticleFamilies,
  listArticles
} from '../../services/articlesApi'

const UButton = resolveComponent('UButton')
const UCheckbox = resolveComponent('UCheckbox')
const UDropdownMenu = resolveComponent('UDropdownMenu')
const UIcon = resolveComponent('UIcon')

const toast = useToast()
const router = useRouter()

const table = ref<any>(null)
const isLoading = ref(false)
const isDeactivating = ref(false)
const items = ref<Article[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const searchQuery = ref('')
const familyFilter = ref<string>('all')
const familyItems = ref<Array<{ label: string, value: string }>>([{ label: 'All families', value: 'all' }])
const requestVersion = ref(0)
type SortField = 'his_article_id' | 'name' | 'lot' | 'stock' | 'pareto_classification' | 'atc' | 'cold_chain'
const sortBy = ref<SortField>('his_article_id')
const sortDir = ref<'asc' | 'desc'>('desc')
const deactivateDialog = reactive<{
  open: boolean
  ids: number[]
  label: string
}>({
  open: false,
  ids: [],
  label: ''
})

const columnVisibility = ref<Record<string, boolean>>({
  select: true,
  his_article_id: true,
  name: true,
  lot: true,
  stock: true,
  pareto_classification: true,
  atc: true,
  cold_chain: true,
  actions: true
})
const rowSelection = ref<Record<string, boolean>>({})

const displayLabels: Record<string, string> = {
  select: 'Select',
  his_article_id: 'HIS Id',
  name: 'Name',
  lot: 'Batch',
  stock: 'Stock',
  pareto_classification: 'Pareto',
  atc: 'ATC',
  cold_chain: 'Cold Chain',
  actions: 'Actions'
}

function formatStock(value: Article['stock']): string {
  if (value == null || value === '') return '-'
  return String(value)
}

function normalizePareto(value: string | null): string {
  if (!value) return '-'
  return value.toUpperCase()
}

function paretoBadgeClasses(value: string | null): string {
  const normalized = normalizePareto(value)
  if (normalized === 'A') return 'border-success/35 bg-success/10 text-success'
  if (normalized === 'B') return 'border-warning/35 bg-warning/10 text-warning'
  if (normalized === 'C') return 'border-error/35 bg-error/10 text-error'
  return 'border-default bg-muted text-muted'
}

function toggleSort(field: SortField): void {
  if (sortBy.value === field) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
    return
  }
  sortBy.value = field
  sortDir.value = 'asc'
}

function sortIcon(field: SortField): string {
  if (sortBy.value !== field) return 'i-lucide-arrow-up-down'
  return sortDir.value === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function renderSortableHeader(label: string, field: SortField) {
  return () =>
    h(UButton, {
      label,
      icon: sortIcon(field),
      color: 'neutral',
      variant: 'ghost',
      class: 'px-0 hover:bg-transparent',
      onClick: () => toggleSort(field)
    })
}

async function loadFamilies(): Promise<void> {
  try {
    const families = await listArticleFamilies(false)
    familyItems.value = [
      { label: 'All families', value: 'all' },
      ...families.map((row) => ({
        label: `Family ${row.value} (${row.count})`,
        value: String(row.value)
      }))
    ]
  } catch (error) {
    toast.add({
      title: 'Failed to load family groups',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  }
}

async function loadArticles(): Promise<void> {
  const version = requestVersion.value + 1
  requestVersion.value = version
  isLoading.value = true
  try {
    const payload = await listArticles({
      page: page.value,
      page_size: pageSize.value,
      search: searchQuery.value.trim() || undefined,
      family_code: familyFilter.value === 'all' ? undefined : Number(familyFilter.value),
      sort_by: sortBy.value,
      sort_dir: sortDir.value
    })
    if (version !== requestVersion.value) return
    items.value = payload.items
    total.value = payload.total
    rowSelection.value = {}
  } catch (error) {
    if (version !== requestVersion.value) return
    toast.add({
      title: 'Failed to load articles',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    if (version === requestVersion.value) {
      isLoading.value = false
    }
  }
}

async function deactivateById(articleId: number): Promise<void> {
  await deactivateArticle(articleId)
}

function openDeactivateDialog(articleIds: number[], label: string): void {
  if (!articleIds.length) return
  deactivateDialog.ids = articleIds
  deactivateDialog.label = label
  deactivateDialog.open = true
}

function closeDeactivateDialog(): void {
  deactivateDialog.open = false
  deactivateDialog.ids = []
  deactivateDialog.label = ''
}

function onDeactivateSelected(): void {
  const rows = table.value?.tableApi?.getFilteredSelectedRowModel().rows ?? []
  if (!rows.length) return
  openDeactivateDialog(
    rows.map((row: Row<Article>) => row.original.id),
    `Deactivate ${rows.length} selected article(s)?`
  )
}

async function onConfirmDeactivate(): Promise<void> {
  if (!deactivateDialog.ids.length) return
  isDeactivating.value = true
  try {
    await Promise.all(deactivateDialog.ids.map((articleId) => deactivateById(articleId)))
    toast.add({
      title: 'Articles deactivated',
      description: `${deactivateDialog.ids.length} article(s) set to inactive.`,
      color: 'success'
    })
    closeDeactivateDialog()
    await Promise.all([loadFamilies(), loadArticles()])
  } catch (error) {
    toast.add({
      title: 'Deactivate failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isDeactivating.value = false
  }
}

function getRowItems(row: Row<Article>) {
  return [
    { type: 'label', label: 'Actions' },
    {
      label: 'View article',
      icon: 'i-lucide-eye',
      onSelect() {
        router.push(`/articles/${row.original.id}`)
      }
    },
    {
      label: 'Copy article Id',
      icon: 'i-lucide-copy',
      onSelect() {
        navigator.clipboard.writeText(row.original.his_article_id)
        toast.add({
          title: 'Copied',
          description: 'HIS article Id copied to clipboard.',
          color: 'success'
        })
      }
    },
    {
      label: 'Edit article',
      icon: 'i-lucide-pencil',
      onSelect() {
        router.push(`/articles/${row.original.id}/edit`)
      }
    },
    { type: 'separator' },
    {
      label: 'Deactivate article',
      icon: 'i-lucide-trash',
      color: 'error',
      onSelect() {
        openDeactivateDialog([row.original.id], `Deactivate article "${row.original.name}"?`)
      }
    }
  ]
}

const columns: TableColumn<Article>[] = [
  {
    id: 'select',
    header: ({ table }) =>
      h(UCheckbox, {
        modelValue: table.getIsSomePageRowsSelected() ? 'indeterminate' : table.getIsAllPageRowsSelected(),
        'onUpdate:modelValue': (value: boolean | 'indeterminate') => table.toggleAllPageRowsSelected(!!value),
        ariaLabel: 'Select all'
      }),
    cell: ({ row }) =>
      h(UCheckbox, {
        modelValue: row.getIsSelected(),
        'onUpdate:modelValue': (value: boolean | 'indeterminate') => row.toggleSelected(!!value),
        ariaLabel: 'Select row'
      })
  },
  { accessorKey: 'his_article_id', header: renderSortableHeader('HIS Id', 'his_article_id') },
  { accessorKey: 'name', header: renderSortableHeader('Name', 'name') },
  { accessorKey: 'lot', header: renderSortableHeader('Batch', 'lot'), cell: ({ row }) => row.original.lot || '-' },
  { accessorKey: 'stock', header: renderSortableHeader('Stock', 'stock'), cell: ({ row }) => formatStock(row.original.stock) },
  {
    accessorKey: 'pareto_classification',
    header: renderSortableHeader('Pareto', 'pareto_classification'),
    cell: ({ row }) => {
      const label = normalizePareto(row.original.pareto_classification)
      return h(
        'span',
        {
          class: `inline-flex min-w-10 justify-center rounded-md border px-2 py-0.5 text-xs font-medium ${paretoBadgeClasses(row.original.pareto_classification)}`
        },
        label
      )
    }
  },
  { accessorKey: 'atc', header: renderSortableHeader('ATC', 'atc'), cell: ({ row }) => row.original.atc || '-' },
  {
    accessorKey: 'cold_chain',
    header: renderSortableHeader('Cold Chain', 'cold_chain'),
    cell: ({ row }) =>
      h(UIcon, {
        name: 'i-lucide-snowflake',
        class: row.original.cold_chain ? 'text-primary size-5' : 'text-muted size-5'
      })
  },
  {
    id: 'actions',
    cell: ({ row }) =>
      h(
        'div',
        { class: 'text-right' },
        h(
          UDropdownMenu,
          { content: { align: 'end' }, items: getRowItems(row) },
          () =>
            h(UButton, {
              icon: 'i-lucide-ellipsis-vertical',
              color: 'neutral',
              variant: 'ghost',
              class: 'ml-auto'
            })
        )
      )
  }
]

const selectedCount = computed(() => table.value?.tableApi?.getFilteredSelectedRowModel().rows.length || 0)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

watch([searchQuery, familyFilter], () => {
  page.value = 1
  void loadArticles()
})

watch([page, pageSize], () => {
  void loadArticles()
})

watch([sortBy, sortDir], () => {
  page.value = 1
  void loadArticles()
})

onMounted(async () => {
  await loadFamilies()
  await loadArticles()
})
</script>

<template>
  <UDashboardPanel id="articles">
    <template #header>
      <UDashboardNavbar title="Articles">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton label="New Article" icon="i-lucide-plus" @click="$router.push('/articles/new')" />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="flex flex-wrap items-center justify-between gap-1.5">
        <UInput
          v-model="searchQuery"
          class="max-w-sm"
          icon="i-lucide-search"
          placeholder="Filter all fields..."
        />

        <div class="flex flex-wrap items-center gap-1.5">
          <UButton
            v-if="selectedCount > 0"
            label="Deactivate"
            color="error"
            variant="subtle"
            icon="i-lucide-trash"
            @click="onDeactivateSelected"
          >
            <template #trailing>
              <UKbd>{{ selectedCount }}</UKbd>
            </template>
          </UButton>

          <USelect
            v-model="familyFilter"
            :items="familyItems"
            :ui="{ trailingIcon: 'group-data-[state=open]:rotate-180 transition-transform duration-200' }"
            class="min-w-48"
          />

          <UDropdownMenu
            :items="
              table?.tableApi
                ?.getAllColumns()
                .filter((column: any) => column.getCanHide())
                .map((column: any) => ({
                  label: displayLabels[column.id] || column.id,
                  type: 'checkbox' as const,
                  checked: column.getIsVisible(),
                  onUpdateChecked(checked: boolean) {
                    table?.tableApi?.getColumn(column.id)?.toggleVisibility(!!checked)
                  },
                  onSelect(e?: Event) {
                    e?.preventDefault()
                  }
                }))
            "
            :content="{ align: 'end' }"
          >
            <UButton label="Display" color="neutral" variant="outline" trailing-icon="i-lucide-settings-2" />
          </UDropdownMenu>
        </div>
      </div>

      <UTable
        ref="table"
        v-model:column-visibility="columnVisibility"
        v-model:row-selection="rowSelection"
        class="shrink-0"
        :data="items"
        :columns="columns"
        :loading="isLoading"
        :ui="{
          base: 'table-fixed border-separate border-spacing-0',
          thead: '[&>tr]:bg-elevated/50 [&>tr]:after:content-none',
          tbody: '[&>tr]:last:[&>td]:border-b-0',
          th: 'py-2 first:rounded-l-lg last:rounded-r-lg border-y border-default first:border-l last:border-r',
          td: 'border-b border-default',
          separator: 'h-0'
        }"
      />

      <div class="flex items-center justify-between gap-3 border-t border-default pt-4 mt-auto">
        <div class="text-sm text-muted">
          {{ selectedCount }} of {{ total }} row(s) selected.
        </div>
        <UPagination
          :default-page="page"
          :items-per-page="pageSize"
          :total="total"
          :page-count="totalPages"
          @update:page="(p: number) => page = p"
        />
      </div>

      <UModal
        v-model:open="deactivateDialog.open"
        title="Deactivate articles"
        :description="deactivateDialog.label"
      >
        <template #body>
          <div class="space-y-4">
            <div class="rounded-md border border-error/30 bg-error/10 p-3 text-sm text-toned">
              Deactivated articles are hidden from active lists but remain in the database.
            </div>
            <div class="flex justify-end gap-2">
              <UButton
                label="Cancel"
                color="neutral"
                variant="subtle"
                :disabled="isDeactivating"
                @click="closeDeactivateDialog"
              />
              <UButton
                label="Deactivate"
                color="error"
                variant="solid"
                icon="i-lucide-trash"
                :loading="isDeactivating"
                :disabled="isDeactivating"
                @click="onConfirmDeactivate"
              />
            </div>
          </div>
        </template>
      </UModal>
    </template>
  </UDashboardPanel>
</template>
