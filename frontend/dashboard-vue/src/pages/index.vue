<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef } from 'vue'
import { VisAxis, VisArea, VisCrosshair, VisLine, VisTooltip, VisXYContainer } from '@unovis/vue'
import { useElementSize } from '@vueuse/core'
import { useDashboard } from '../composables/useDashboard'
import {
  getDatabaseSummary,
  listImportBatches,
  type DatabaseTableSummary,
  type ImportBatch
} from '../services/importExportApi'

type TableChartPoint = {
  table: string
  rows: number
}

const { isNotificationsSlideoverOpen } = useDashboard()
const toast = useToast()

const chartCardRef = useTemplateRef<HTMLElement | null>('chartCardRef')
const { width } = useElementSize(chartCardRef)

const isLoading = ref(true)
const isRefreshing = ref(false)
const databaseSummary = ref<DatabaseTableSummary[]>([])
const recentImports = ref<ImportBatch[]>([])

const EXCLUDED_TABLES = new Set(['raw_data', 'consumptions_data'])

const dashboardTables = computed(() =>
  databaseSummary.value
    .filter((row) => !EXCLUDED_TABLES.has(row.table_name))
    .sort((a, b) => b.rows_count - a.rows_count)
)

const totalRows = computed(() => dashboardTables.value.reduce((acc, row) => acc + row.rows_count, 0))
const totalColumns = computed(() => dashboardTables.value.reduce((acc, row) => acc + row.columns_count, 0))
const trackedTableCount = computed(() => dashboardTables.value.length)
const largestTable = computed(() => dashboardTables.value[0] ?? null)

const tableChartData = computed<TableChartPoint[]>(() =>
  dashboardTables.value.slice(0, 10).map((row) => ({
    table: row.table_name,
    rows: row.rows_count
  }))
)

const x = (_: TableChartPoint, index: number) => index
const y = (record: TableChartPoint) => record.rows

function xTicks(index: number): string {
  const row = tableChartData.value[index]
  if (!row) return ''
  const step = Math.max(1, Math.ceil(tableChartData.value.length / 5))
  if (index % step !== 0 && index !== tableChartData.value.length - 1) return ''
  return row.table
}

function chartTooltip(point: TableChartPoint): string {
  return `${point.table}: ${point.rows} rows`
}

function formatDate(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString()
}

async function loadDashboard(): Promise<void> {
  if (isRefreshing.value) return
  isRefreshing.value = true
  try {
    const [tables, imports] = await Promise.all([
      getDatabaseSummary(),
      listImportBatches(8, 0)
    ])
    databaseSummary.value = tables
    recentImports.value = imports
  } catch (error) {
    toast.add({
      title: 'Failed to load dashboard',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isLoading.value = false
    isRefreshing.value = false
  }
}

onMounted(async () => {
  await loadDashboard()
})
</script>

<template>
  <UDashboardPanel id="home-dashboard">
    <template #header>
      <UDashboardNavbar title="Home Dashboard" :ui="{ right: 'gap-2' }">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #right>
          <UButton
            label="Refresh"
            icon="i-lucide-refresh-cw"
            color="neutral"
            variant="outline"
            :loading="isRefreshing"
            @click="loadDashboard"
          />
          <UTooltip text="Notifications" :shortcuts="['N']">
            <UButton
              color="neutral"
              variant="ghost"
              square
              @click="isNotificationsSlideoverOpen = true"
            >
              <UChip color="error" inset>
                <UIcon name="i-lucide-bell" class="size-5 shrink-0" />
              </UChip>
            </UButton>
          </UTooltip>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div v-if="isLoading" class="space-y-4">
        <USkeleton class="h-28 w-full" />
        <USkeleton class="h-80 w-full" />
        <USkeleton class="h-80 w-full" />
      </div>

      <div v-else class="space-y-4">
        <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <UCard>
            <p class="text-xs uppercase text-dimmed">Tracked Tables</p>
            <p class="mt-1 text-2xl font-semibold text-highlighted">{{ trackedTableCount }}</p>
          </UCard>
          <UCard>
            <p class="text-xs uppercase text-dimmed">Total Rows</p>
            <p class="mt-1 text-2xl font-semibold text-highlighted">{{ totalRows }}</p>
          </UCard>
          <UCard>
            <p class="text-xs uppercase text-dimmed">Total Columns</p>
            <p class="mt-1 text-2xl font-semibold text-highlighted">{{ totalColumns }}</p>
          </UCard>
          <UCard>
            <p class="text-xs uppercase text-dimmed">Largest Table</p>
            <p class="mt-1 text-sm font-semibold text-highlighted">
              {{ largestTable?.table_name || 'N/A' }}
            </p>
            <p class="text-xs text-dimmed">{{ largestTable?.rows_count ?? 0 }} rows</p>
          </UCard>
        </div>

        <div class="grid gap-4 xl:grid-cols-3">
          <UCard
            ref="chartCardRef"
            class="xl:col-span-2"
            :ui="{ root: 'overflow-visible', body: 'px-0! pt-0! pb-3!' }"
          >
            <template #header>
              <h2 class="text-base font-semibold text-highlighted">Rows Distribution by Table</h2>
            </template>
            <div v-if="!tableChartData.length" class="px-4 pb-4 text-sm text-dimmed">
              No table data available.
            </div>
            <VisXYContainer
              v-else
              :data="tableChartData"
              :padding="{ top: 24 }"
              class="h-72"
              :width="width"
            >
              <VisLine
                :x="x"
                :y="y"
                color="var(--ui-primary)"
              />
              <VisArea
                :x="x"
                :y="y"
                color="var(--ui-primary)"
                :opacity="0.12"
              />
              <VisAxis
                type="x"
                :x="x"
                :tick-format="xTicks"
              />
              <VisCrosshair
                color="var(--ui-primary)"
                :template="chartTooltip"
              />
              <VisTooltip />
            </VisXYContainer>
          </UCard>

          <UCard>
            <template #header>
              <h2 class="text-base font-semibold text-highlighted">Latest Imports</h2>
            </template>
            <div v-if="!recentImports.length" class="text-sm text-dimmed">
              No imports found yet.
            </div>
            <div v-else class="space-y-3">
              <div
                v-for="batch in recentImports"
                :key="batch.id"
                class="rounded-md border border-default px-3 py-2"
              >
                <p class="truncate text-sm font-medium text-highlighted">{{ batch.file_name }}</p>
                <p class="text-xs text-dimmed">{{ formatDate(batch.imported_at) }}</p>
                <p class="text-xs text-dimmed">{{ batch.rows_count }} rows</p>
              </div>
            </div>
          </UCard>
        </div>

        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Database Tables Overview</h2>
          </template>

          <div v-if="!dashboardTables.length" class="text-sm text-dimmed">
            No table metadata available.
          </div>
          <div v-else class="overflow-x-auto rounded-md border border-default">
            <table class="min-w-full divide-y divide-default text-sm">
              <thead class="bg-elevated">
                <tr>
                  <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Table</th>
                  <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Rows</th>
                  <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Columns</th>
                  <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Column List</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-default">
                <tr
                  v-for="row in dashboardTables"
                  :key="row.table_name"
                >
                  <td class="px-3 py-2 text-muted">{{ row.table_name }}</td>
                  <td class="px-3 py-2 text-muted">{{ row.rows_count }}</td>
                  <td class="px-3 py-2 text-muted">{{ row.columns_count }}</td>
                  <td class="px-3 py-2 text-muted">{{ row.columns.join(', ') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </UCard>
      </div>
    </template>
  </UDashboardPanel>
</template>

<style scoped>
.unovis-xy-container {
  --vis-axis-grid-color: var(--ui-border);
  --vis-axis-tick-color: var(--ui-border);
  --vis-axis-tick-label-color: var(--ui-text-dimmed);
  --vis-tooltip-background-color: var(--ui-bg);
  --vis-tooltip-border-color: var(--ui-border);
  --vis-tooltip-text-color: var(--ui-text-highlighted);
}
</style>
