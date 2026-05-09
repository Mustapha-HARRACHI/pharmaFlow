<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import type { ImportBatch, ImportSummary, RawDataRead } from '../services/importExportApi'
import {
  downloadCleanedDataByBatch,
  downloadRawDataByBatch,
  getImportBatchAnalysis,
  getImportBatchRawData,
  listImportBatches,
  uploadConsumptionsFile
} from '../services/importExportApi'

const toast = useToast()

const SUPPORTED_EXTENSIONS = ['.xlsx', '.xlsm', '.xltx', '.xltm', '.csv']
const acceptedFileTypes = SUPPORTED_EXTENSIONS.join(',')
const RAW_PREVIEW_COLUMNS = [
  'code_dci',
  'dci',
  'numero',
  'fecha',
  'idarticulo',
  'familia',
  'grupo',
  'subgrupo',
  'article',
  'qte',
  'service'
] as const

type RawPreviewColumn = (typeof RAW_PREVIEW_COLUMNS)[number]

const selectedFile = ref<File | null>(null)
const isImporting = ref(false)
const importProgress = ref<number | null>(null)

const importActivity = ref<ImportBatch[]>([])
const isLoadingImportActivity = ref(false)
const visibleImportCount = ref(5)
const importPageSize = 50

const selectedImportBatchId = ref<number | null>(null)
const selectedAnalysis = ref<ImportSummary | null>(null)
const selectedRawPreview = ref<RawDataRead[]>([])
const isLoadingSelectedAnalysis = ref(false)

const analysisCacheByBatchId = ref<Record<number, ImportSummary>>({})
const cleanedAvailabilityByBatchId = ref<Record<number, boolean>>({})
const fileSizeByBatchId = ref<Record<number, number>>({})
const isLoadingAvailabilityByBatchId = ref<Record<number, boolean>>({})

const isDownloadingRawByBatchId = ref<Record<number, boolean>>({})
const isDownloadingCleanedByBatchId = ref<Record<number, boolean>>({})

const visibleImportBatches = computed(() => importActivity.value.slice(0, visibleImportCount.value))
const hasMoreImports = computed(() => importActivity.value.length > visibleImportCount.value)

const importProgressLabel = computed(() => {
  if (!isImporting.value) return 'Ready to import.'
  if (importProgress.value === null) return 'Importing file...'
  return `Importing file... ${importProgress.value}%`
})

watch(selectedFile, (value) => {
  if (Array.isArray(value)) {
    selectedFile.value = value[0] ?? null
  }
})

watch(visibleImportBatches, (batches) => {
  void preloadCleanedAvailability(batches.map(batch => batch.id))
})

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes <= 0) return 'Unknown size'
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let unitIndex = 0
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024
    unitIndex += 1
  }
  return `${value.toFixed(unitIndex === 0 ? 0 : 2)} ${units[unitIndex]}`
}

function formatDate(value: string | null): string {
  if (!value) return 'N/A'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return 'N/A'
  return parsed.toLocaleString()
}

function toCellValue(row: RawDataRead, column: RawPreviewColumn): string {
  const value = row[column]
  return value == null ? '' : String(value)
}

function getImportSize(importBatchId: number): string {
  return formatBytes(fileSizeByBatchId.value[importBatchId] ?? null)
}

function isCleanedExportAvailable(importBatchId: number): boolean {
  return cleanedAvailabilityByBatchId.value[importBatchId] === true
}

function showMoreImports(): void {
  visibleImportCount.value += 5
}

function triggerDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(objectUrl)
}

async function preloadCleanedAvailability(importBatchIds: number[]): Promise<void> {
  const targets = importBatchIds.filter((importBatchId) => {
    if (cleanedAvailabilityByBatchId.value[importBatchId] !== undefined) return false
    if (isLoadingAvailabilityByBatchId.value[importBatchId]) return false
    return true
  })

  await Promise.all(targets.map(async (importBatchId) => {
    isLoadingAvailabilityByBatchId.value[importBatchId] = true
    try {
      const summary = await getImportBatchAnalysis(importBatchId)
      analysisCacheByBatchId.value[importBatchId] = summary
      cleanedAvailabilityByBatchId.value[importBatchId] = summary.normalized_rows_inserted > 0
    } catch {
      cleanedAvailabilityByBatchId.value[importBatchId] = false
    } finally {
      isLoadingAvailabilityByBatchId.value[importBatchId] = false
    }
  }))
}

async function refreshImportActivity(): Promise<void> {
  isLoadingImportActivity.value = true

  try {
    const rows: ImportBatch[] = []
    let page = 1

    while (true) {
      const payload = await listImportBatches(page, importPageSize)
      rows.push(...payload)
      if (payload.length < importPageSize) break
      page += 1
    }

    importActivity.value = rows
    if (visibleImportCount.value > rows.length && rows.length >= 5) {
      visibleImportCount.value = rows.length
    }

    await preloadCleanedAvailability(rows.slice(0, visibleImportCount.value).map(batch => batch.id))
  } catch (error) {
    toast.add({
      title: 'Failed to load import activity',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isLoadingImportActivity.value = false
  }
}

async function importFile(): Promise<void> {
  if (!selectedFile.value || isImporting.value) return

  isImporting.value = true
  importProgress.value = 0

  const file = selectedFile.value
  try {
    const summary = await uploadConsumptionsFile(file)
    fileSizeByBatchId.value[summary.import_batch_id] = file.size
    analysisCacheByBatchId.value[summary.import_batch_id] = summary
    cleanedAvailabilityByBatchId.value[summary.import_batch_id] = summary.normalized_rows_inserted > 0

    toast.add({
      title: summary.status === 'success'
        ? 'Import completed'
        : summary.status === 'partial_success'
          ? 'Import completed with warnings'
          : 'Import failed',
      description: `${summary.file_name} imported.`,
      color: summary.status === 'success' ? 'success' : summary.status === 'partial_success' ? 'warning' : 'error'
    })
  } catch (error) {
    toast.add({
      title: 'Import failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    importProgress.value = 100
    selectedFile.value = null
    isImporting.value = false
    importProgress.value = null
    await refreshImportActivity()
  }
}

async function viewAnalysis(importBatchId: number): Promise<void> {
  selectedImportBatchId.value = importBatchId
  selectedAnalysis.value = null
  selectedRawPreview.value = []
  isLoadingSelectedAnalysis.value = true

  try {
    const [analysis, rawPreviewPage] = await Promise.all([
      analysisCacheByBatchId.value[importBatchId]
        ? Promise.resolve(analysisCacheByBatchId.value[importBatchId])
        : getImportBatchAnalysis(importBatchId),
      getImportBatchRawData(importBatchId, 1, 5)
    ])

    analysisCacheByBatchId.value[importBatchId] = analysis
    cleanedAvailabilityByBatchId.value[importBatchId] = analysis.normalized_rows_inserted > 0

    selectedAnalysis.value = analysis
    selectedRawPreview.value = rawPreviewPage.items
  } catch (error) {
    toast.add({
      title: 'Failed to load analysis',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
    selectedImportBatchId.value = null
  } finally {
    isLoadingSelectedAnalysis.value = false
  }
}

async function exportRawBatch(importBatchId: number): Promise<void> {
  if (isDownloadingRawByBatchId.value[importBatchId]) return
  isDownloadingRawByBatchId.value[importBatchId] = true

  try {
    const payload = await downloadRawDataByBatch(importBatchId)
    triggerDownload(payload.blob, `raw_import_${importBatchId}.csv`)
    toast.add({
      title: 'Raw export started',
      description: 'The download has started.',
      color: 'success'
    })
  } catch (error) {
    toast.add({
      title: 'Raw export failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isDownloadingRawByBatchId.value[importBatchId] = false
  }
}

async function exportCleanedBatch(importBatchId: number): Promise<void> {
  if (!isCleanedExportAvailable(importBatchId)) return
  if (isDownloadingCleanedByBatchId.value[importBatchId]) return
  isDownloadingCleanedByBatchId.value[importBatchId] = true

  try {
    const payload = await downloadCleanedDataByBatch(importBatchId)
    triggerDownload(payload.blob, `cleaned_import_${importBatchId}.csv`)
    toast.add({
      title: 'Cleaned export started',
      description: 'The download has started.',
      color: 'success'
    })
  } catch (error) {
    toast.add({
      title: 'Cleaned export failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isDownloadingCleanedByBatchId.value[importBatchId] = false
  }
}

onMounted(async () => {
  await refreshImportActivity()
})
</script>

<template>
  <UDashboardPanel id="import-export">
    <template #header>
      <UDashboardNavbar title="Import & Export">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
        <UCard>
          <template #header>
            <div class="flex items-center justify-between gap-4">
              <div>
                <h2 class="text-base font-semibold text-highlighted">Upload File</h2>
                <p class="text-sm text-dimmed">
                  Supported formats: {{ SUPPORTED_EXTENSIONS.join(', ') }}
                </p>
              </div>
            </div>
          </template>

          <UFileUpload
            v-model="selectedFile"
            :accept="acceptedFileTypes"
            :disabled="isImporting"
            :interactive="false"
            variant="area"
            label="Drag and drop your file here"
            description="Upload one file at a time."
            class="min-h-44"
          >
            <template #actions="{ open }">
              <UButton
                label="Select File"
                icon="i-lucide-folder-open"
                color="neutral"
                variant="outline"
                :disabled="isImporting"
                @click="open()"
              />
            </template>
          </UFileUpload>

          <div class="mt-4 flex flex-wrap items-center gap-3">
            <UButton
              label="Import File"
              icon="i-lucide-play"
              color="primary"
              :loading="isImporting"
              :disabled="!selectedFile || isImporting"
              @click="importFile"
            />
            <span class="text-sm text-dimmed">{{ importProgressLabel }}</span>
          </div>

          <div v-if="isImporting" class="mt-3">
            <UProgress v-model="importProgress" />
          </div>
        </UCard>

        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Import Activity</h2>
          </template>

          <div v-if="isLoadingImportActivity" class="space-y-3">
            <USkeleton class="h-10 w-full" />
            <USkeleton class="h-10 w-full" />
            <USkeleton class="h-10 w-full" />
          </div>

          <div v-else-if="!importActivity.length" class="text-sm text-dimmed">
            No imports found yet.
          </div>

          <div v-else class="space-y-3">
            <div
              v-for="batch in visibleImportBatches"
              :key="batch.id"
              class="rounded-md border border-default px-4 py-3"
            >
              <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                <div class="min-w-0">
                  <p class="truncate text-sm font-medium text-highlighted">{{ batch.file_name }}</p>
                  <p class="text-xs text-dimmed">Imported at {{ formatDate(batch.imported_at) }}</p>
                </div>

                <div class="flex flex-wrap items-center gap-2">
                  <UButton
                    label="View analysis"
                    color="neutral"
                    variant="outline"
                    size="sm"
                    :loading="selectedImportBatchId === batch.id && isLoadingSelectedAnalysis"
                    @click="viewAnalysis(batch.id)"
                  />
                  <UButton
                    label="Export raw"
                    color="neutral"
                    variant="soft"
                    size="sm"
                    :loading="isDownloadingRawByBatchId[batch.id]"
                    @click="exportRawBatch(batch.id)"
                  />
                  <UButton
                    label="Export cleaned"
                    color="neutral"
                    variant="soft"
                    size="sm"
                    :loading="isDownloadingCleanedByBatchId[batch.id]"
                    :disabled="!isCleanedExportAvailable(batch.id)"
                    @click="exportCleanedBatch(batch.id)"
                  />
                </div>
              </div>
            </div>

            <div v-if="hasMoreImports" class="pt-1">
              <UButton
                label="Show more"
                color="neutral"
                variant="outline"
                size="sm"
                @click="showMoreImports"
              />
            </div>
          </div>
        </UCard>

        <UCard v-if="selectedImportBatchId">
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Analysis</h2>
          </template>

          <div v-if="isLoadingSelectedAnalysis" class="space-y-3">
            <USkeleton class="h-12 w-full" />
            <USkeleton class="h-24 w-full" />
            <USkeleton class="h-32 w-full" />
          </div>

          <div v-else-if="selectedAnalysis" class="space-y-5">
            <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Name</p>
                <p class="text-sm font-semibold text-highlighted break-all">{{ selectedAnalysis.file_name }}</p>
              </div>
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Size</p>
                <p class="text-sm font-semibold text-highlighted">{{ getImportSize(selectedAnalysis.import_batch_id) }}</p>
              </div>
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Rows</p>
                <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.total_rows }}</p>
              </div>
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Columns</p>
                <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.total_columns }}</p>
              </div>
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Missing values</p>
                <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.missing_values_total }}</p>
              </div>
              <div class="rounded-md border border-default p-3">
                <p class="text-xs text-dimmed">Duplicate rows</p>
                <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.duplicated_rows_count }}</p>
              </div>
            </div>

            <div class="space-y-2">
              <p class="text-xs text-dimmed">Detected columns</p>
              <div class="flex flex-wrap gap-2">
                <UBadge
                  v-for="column in selectedAnalysis.detected_columns"
                  :key="`${selectedAnalysis.import_batch_id}-${column}`"
                  color="neutral"
                  variant="subtle"
                >
                  {{ column }}
                </UBadge>
                <span v-if="!selectedAnalysis.detected_columns.length" class="text-sm text-dimmed">
                  No detected columns.
                </span>
              </div>
            </div>

            <div class="space-y-2">
              <p class="text-xs text-dimmed">Raw data preview (head 5)</p>

              <div
                v-if="!selectedRawPreview.length"
                class="rounded-md border border-default p-3 text-sm text-dimmed"
              >
                No raw rows available for this import.
              </div>

              <div v-else class="overflow-x-auto rounded-md border border-default">
                <table class="min-w-full divide-y divide-default text-sm">
                  <thead class="bg-elevated">
                    <tr>
                      <th
                        v-for="column in RAW_PREVIEW_COLUMNS"
                        :key="`header-${column}`"
                        class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed"
                      >
                        {{ column }}
                      </th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-default">
                    <tr
                      v-for="row in selectedRawPreview"
                      :key="`row-${row.id}`"
                    >
                      <td
                        v-for="column in RAW_PREVIEW_COLUMNS"
                        :key="`row-${row.id}-${column}`"
                        class="px-3 py-2 text-muted whitespace-nowrap"
                      >
                        {{ toCellValue(row, column) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </UCard>
      </div>
    </template>
  </UDashboardPanel>
</template>
