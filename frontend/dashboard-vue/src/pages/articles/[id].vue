<script setup lang="ts">
import { computed, h, onMounted, ref, resolveComponent, shallowRef, useTemplateRef, watch } from 'vue'
import { format, sub } from 'date-fns'
import { useRoute, useRouter } from 'vue-router'
import type { TableColumn } from '@nuxt/ui'
import { useElementSize } from '@vueuse/core'
import { VisArea, VisAxis, VisCrosshair, VisLine, VisTooltip, VisXYContainer } from '@unovis/vue'

import {
  getArticle,
  getArticleConsumptionDashboard,
  type Article,
  type ArticleConsumptionDashboard
} from '../../services/articlesApi'
import type { Period, Range } from '../../types'

const route = useRoute('/articles/[id]')
const router = useRouter()
const toast = useToast()
const UBadge = resolveComponent('UBadge')

const isLoading = ref(true)
const article = ref<Article | null>(null)
const dashboard = ref<ArticleConsumptionDashboard | null>(null)
const isLoadingDashboard = ref(false)
const dashboardRequestVersion = ref(0)
const isRangeInitialized = ref(false)
const isSyncingRangeFromApi = ref(false)
const articleId = computed(() => Number(route.params.id))

const range = shallowRef<Range>({
  start: sub(new Date(), { days: 14 }),
  end: new Date()
})
const period = ref<Period>('daily')
const chartCardRef = useTemplateRef<HTMLElement | null>('chartCardRef')
const { width } = useElementSize(chartCardRef)

type SaleStatus = 'paid' | 'failed' | 'refunded'
type ArticleTableRow = {
  id: string
  date: string
  status: SaleStatus
  email: string
  amount: number
}

const stats = computed(() => {
  const data = dashboard.value
  const totalQuantity = Number(data?.total_quantity ?? 0)
  return [
    {
      title: 'Customers',
      icon: 'i-lucide-users',
      value: data?.unique_services_count ?? 0
    },
    {
      title: 'Conversions',
      icon: 'i-lucide-chart-pie',
      value: data?.active_days_count ?? 0
    },
    {
      title: 'Total Quantity',
      icon: 'i-lucide-circle-dollar-sign',
      value: Number.isFinite(totalQuantity) ? totalQuantity.toFixed(2) : '0.00'
    },
    {
      title: 'Orders',
      icon: 'i-lucide-shopping-cart',
      value: data?.consumption_count ?? 0
    }
  ]
})

type ChartPoint = { date: Date, amount: number }
const chartData = computed<ChartPoint[]>(() =>
  (dashboard.value?.chart ?? []).map((point) => ({
    date: new Date(point.bucket_date),
    amount: Number(point.quantity)
  }))
)

const chartTotal = computed(() =>
  chartData.value.reduce((acc, item) => acc + (Number.isFinite(item.amount) ? item.amount : 0), 0)
)

const chartX = (_: ChartPoint, index: number) => index
const chartY = (point: ChartPoint) => point.amount

function chartDateLabel(value: Date): string {
  if (period.value === 'monthly') return format(value, 'MMM yyyy')
  if (period.value === 'weekly') return `Wk ${format(value, 'd MMM')}`
  return format(value, 'd MMM')
}

function xTicks(index: number): string {
  if (index === 0 || index === chartData.value.length - 1 || !chartData.value[index]) {
    return chartData.value[index] ? chartDateLabel(chartData.value[index].date) : ''
  }
  const step = Math.max(1, Math.floor(chartData.value.length / 6))
  return index % step === 0 ? chartDateLabel(chartData.value[index].date) : ''
}

function chartTooltip(point: ChartPoint): string {
  return `${chartDateLabel(point.date)}: ${point.amount.toFixed(2)}`
}

function normalizeApiDate(value: Date): string {
  const year = value.getFullYear()
  const month = `${value.getMonth() + 1}`.padStart(2, '0')
  const day = `${value.getDate()}`.padStart(2, '0')
  return `${year}-${month}-${day}`
}

const tableRows = computed<ArticleTableRow[]>(() => {
  const statuses: SaleStatus[] = ['paid', 'failed', 'refunded']
  return (dashboard.value?.rows ?? []).slice(0, 50).map((row, index) => {
    const quantity = Number(row.total_quantity)
    const amount = Number.isFinite(quantity) ? Math.max(0, Math.round(quantity * 100)) : 0
    return {
      id: row.idarticulo,
      date: row.consumption_date,
      status: statuses[index % statuses.length],
      email: row.article_name || '-',
      amount
    }
  })
})

const columns: TableColumn<ArticleTableRow>[] = [
  {
    accessorKey: 'id',
    header: 'ID'
  },
  {
    accessorKey: 'date',
    header: 'Date',
    cell: ({ row }) => {
      const parsed = new Date(row.getValue('date'))
      if (Number.isNaN(parsed.getTime())) return row.getValue('date')
      return parsed.toLocaleDateString('en-US', {
        day: 'numeric',
        month: 'short',
        year: 'numeric'
      })
    }
  },
  {
    accessorKey: 'status',
    header: 'Status',
    cell: ({ row }) => {
      const color = {
        paid: 'success' as const,
        failed: 'error' as const,
        refunded: 'neutral' as const
      }[row.getValue('status') as SaleStatus]
      return h(UBadge, { class: 'capitalize', variant: 'subtle', color }, () => row.getValue('status'))
    }
  },
  {
    accessorKey: 'email',
    header: 'Email'
  },
  {
    accessorKey: 'amount',
    header: () => h('div', { class: 'text-right' }, 'Amount'),
    cell: ({ row }) => {
      const value = Number(row.getValue('amount'))
      const formatted = new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'EUR'
      }).format(value)
      return h('div', { class: 'text-right font-medium' }, formatted)
    }
  }
]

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

async function loadConsumptionDashboard(): Promise<void> {
  if (!article.value) return
  const version = dashboardRequestVersion.value + 1
  dashboardRequestVersion.value = version
  isLoadingDashboard.value = true
  try {
    const payload = await getArticleConsumptionDashboard({
      article_id: article.value.id,
      start_date: normalizeApiDate(range.value.start),
      end_date: normalizeApiDate(range.value.end),
      period: period.value
    })
    if (version !== dashboardRequestVersion.value) return
    dashboard.value = payload
  } catch (error) {
    if (version !== dashboardRequestVersion.value) return
    toast.add({
      title: 'Failed to load consumption dashboard',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    if (version === dashboardRequestVersion.value) {
      isLoadingDashboard.value = false
    }
  }
}

async function initializeDashboardRangeFromData(): Promise<void> {
  if (!article.value || isRangeInitialized.value) return

  const version = dashboardRequestVersion.value + 1
  dashboardRequestVersion.value = version
  isLoadingDashboard.value = true
  try {
    const payload = await getArticleConsumptionDashboard({
      article_id: article.value.id,
      period: period.value
    })
    if (version !== dashboardRequestVersion.value) return
    dashboard.value = payload

    if (payload.available_end_date) {
      const end = new Date(payload.available_end_date)
      const startCandidate = payload.available_start_date
        ? new Date(payload.available_start_date)
        : sub(end, { days: 14 })
      const fourteenDaysBeforeEnd = sub(end, { days: 14 })
      const start = startCandidate > fourteenDaysBeforeEnd ? startCandidate : fourteenDaysBeforeEnd

      isSyncingRangeFromApi.value = true
      range.value = { start, end }
      isSyncingRangeFromApi.value = false
    }
  } catch (error) {
    if (version !== dashboardRequestVersion.value) return
    toast.add({
      title: 'Failed to initialize article range',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    if (version === dashboardRequestVersion.value) {
      isLoadingDashboard.value = false
      isRangeInitialized.value = true
    }
  }
}

watch([range, period], () => {
  if (!isRangeInitialized.value || isSyncingRangeFromApi.value) return
  void loadConsumptionDashboard()
})

onMounted(async () => {
  await loadArticle()
  await initializeDashboardRangeFromData()
  await loadConsumptionDashboard()
})
</script>

<template>
  <UDashboardPanel id="article-view">
    <template #header>
      <UDashboardNavbar :title="article ? `Article Consultation - ${article.name}` : 'Article Consultation'" :ui="{ right: 'gap-3' }">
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

      <UDashboardToolbar>
        <template #left>
          <HomeDateRangePicker v-model="range" class="-ms-1" />
          <HomePeriodSelect v-model="period" :range="range" />
        </template>
      </UDashboardToolbar>
    </template>

    <template #body>
      <div v-if="isLoading" class="space-y-3">
        <USkeleton class="h-10 w-full" />
        <USkeleton class="h-64 w-full" />
        <USkeleton class="h-64 w-full" />
      </div>

      <div v-else class="space-y-6">
        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <UPageCard
            v-for="stat in stats"
            :key="stat.title"
            :icon="stat.icon"
            :title="stat.title"
            variant="subtle"
            :ui="{
              container: 'gap-y-1.5',
              wrapper: 'items-start',
              leading: 'p-2.5 rounded-full bg-primary/10 ring ring-inset ring-primary/25',
              title: 'font-normal text-muted text-xs uppercase'
            }"
          >
            <div class="flex items-center gap-2">
              <span class="text-2xl font-semibold text-highlighted">
                {{ stat.value }}
              </span>
            </div>
          </UPageCard>
        </div>

        <UCard
          ref="chartCardRef"
          :ui="{ root: 'overflow-visible', body: 'px-0! pt-0! pb-3!' }"
        >
          <template #header>
            <div>
              <p class="text-xs text-muted uppercase mb-1.5">
                Article Consumption
              </p>
              <p class="text-3xl text-highlighted font-semibold">
                {{ chartTotal.toFixed(2) }}
              </p>
            </div>
          </template>

          <div v-if="isLoadingDashboard" class="px-4 pb-4">
            <USkeleton class="h-96 w-full" />
          </div>

          <VisXYContainer
            v-else
            :data="chartData"
            :padding="{ top: 40 }"
            class="h-96"
            :width="width"
          >
            <VisLine
              :x="chartX"
              :y="chartY"
              color="var(--ui-primary)"
            />
            <VisArea
              :x="chartX"
              :y="chartY"
              color="var(--ui-primary)"
              :opacity="0.1"
            />

            <VisAxis
              type="x"
              :x="chartX"
              :tick-format="xTicks"
            />

            <VisCrosshair
              color="var(--ui-primary)"
              :template="chartTooltip"
            />

            <VisTooltip />
          </VisXYContainer>
        </UCard>

        <UTable
          :data="tableRows"
          :columns="columns"
          class="shrink-0"
          :loading="isLoadingDashboard"
          :ui="{
            base: 'table-fixed border-separate border-spacing-0',
            thead: '[&>tr]:bg-elevated/50 [&>tr]:after:content-none',
            tbody: '[&>tr]:last:[&>td]:border-b-0',
            th: 'first:rounded-l-lg last:rounded-r-lg border-y border-default first:border-l last:border-r',
            td: 'border-b border-default'
          }"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>

<style scoped>
.unovis-xy-container {
  --vis-crosshair-line-stroke-color: var(--ui-primary);
  --vis-crosshair-circle-stroke-color: var(--ui-bg);
  --vis-axis-grid-color: var(--ui-border);
  --vis-axis-tick-color: var(--ui-border);
  --vis-axis-tick-label-color: var(--ui-text-dimmed);
  --vis-tooltip-background-color: var(--ui-bg);
  --vis-tooltip-border-color: var(--ui-border);
  --vis-tooltip-text-color: var(--ui-text-highlighted);
}
</style>
