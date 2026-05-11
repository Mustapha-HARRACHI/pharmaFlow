<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import type {
  ArticleImportSummary,
  DatabaseTableSummary,
  ImportBatch
} from '../services/importExportApi'
import {
  downloadDatabaseZip,
  getDatabaseSummary,
  getImportBatchAnalysis,
  listImportBatches,
  uploadImportFile
} from '../services/importExportApi'

const toast = useToast()

const importOpen = ref(true)
const exportOpen = ref(false)

const selectedFile = ref<File | null>(null)
const isImporting = ref(false)

const importActivity = ref<ImportBatch[]>([])
const importOffset = ref(0)
const importPageSize = 5
const hasMoreImports = ref(false)
const isLoadingImportActivity = ref(false)

const selectedAnalysis = ref<ArticleImportSummary | null>(null)
const isLoadingAnalysis = ref(false)
const selectedImportBatchId = ref<number | null>(null)

const databaseSummary = ref<DatabaseTableSummary[]>([])
const isLoadingDatabaseSummary = ref(false)
const isDownloadingDatabaseZip = ref(false)

const rejectedMissingIdarticuloCount = computed(() => {
  const rejectedRows = selectedAnalysis.value?.rejected_rows
  if (!rejectedRows) return 0
  return rejectedRows.missing_idarticulo_count ?? rejectedRows.empty_idarticulo ?? 0
})

const rejectedMissingArticleCount = computed(() => {
  const rejectedRows = selectedAnalysis.value?.rejected_rows
  if (!rejectedRows) return 0
  return rejectedRows.missing_article_count ?? rejectedRows.empty_article ?? 0
})

const rejectedMissingIdarticuloAndArticleCount = computed(() => {
  const rejectedRows = selectedAnalysis.value?.rejected_rows
  if (!rejectedRows) return 0
  return rejectedRows.missing_idarticulo_and_article_count ?? 0
})

const acceptedFileTypes = '.xlsx'

watch(selectedFile, (value) => {
  if (Array.isArray(value)) {
    selectedFile.value = value[0] ?? null
  }
})

function formatDate(value: string | null): string {
  if (!value) return 'N/A'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return 'N/A'
  return parsed.toLocaleString()
}

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes <= 0) return 'Unknown size'
  const units = ['B', 'KB', 'MB', 'GB']
  let size = bytes
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024
    unit += 1
  }
  return `${size.toFixed(unit === 0 ? 0 : 2)} ${units[unit]}`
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

function validateSelectedFile(): string | null {
  if (!selectedFile.value) return 'Please choose a file first.'
  const lowerName = selectedFile.value.name.toLowerCase()
  const allowedExtensions = ['.xlsx']
  if (!allowedExtensions.some((ext) => lowerName.endsWith(ext))) {
    return 'Unsupported file type. Accepted format is: .xlsx.'
  }
  return null
}

async function loadImportActivity(reset = false): Promise<void> {
  if (isLoadingImportActivity.value) return
  isLoadingImportActivity.value = true

  try {
    if (reset) {
      importOffset.value = 0
      importActivity.value = []
      hasMoreImports.value = false
    }

    const rows = await listImportBatches(importPageSize + 1, importOffset.value)
    const pageRows = rows.slice(0, importPageSize)
    hasMoreImports.value = rows.length > importPageSize

    if (reset) {
      importActivity.value = pageRows
      if (pageRows.length > 0 && selectedImportBatchId.value !== pageRows[0].id) {
        await onViewAnalysis(pageRows[0].id)
      }
    } else {
      importActivity.value = [...importActivity.value, ...pageRows]
    }
    importOffset.value += pageRows.length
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

async function onImportFile(): Promise<void> {
  const validationError = validateSelectedFile()
  if (validationError) {
    toast.add({
      title: 'Invalid file',
      description: validationError,
      color: 'warning'
    })
    return
  }

  if (!selectedFile.value || isImporting.value) return
  isImporting.value = true

  let importSucceeded = false
  try {
    const summary = await uploadImportFile(selectedFile.value)
    selectedAnalysis.value = summary
    selectedImportBatchId.value = summary.import_batch_id
    importSucceeded = true

    toast.add({
      title: summary.status === 'success' ? 'Import completed' : 'Import completed with warnings',
      description: `${summary.file_name} imported.`,
      color: summary.status === 'success' ? 'success' : 'warning'
    })
    await loadImportActivity(true)
  } catch (error) {
    toast.add({
      title: 'Import failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isImporting.value = false
    if (importSucceeded) {
      selectedFile.value = null
    }
  }
}

async function onViewAnalysis(importBatchId: number): Promise<void> {
  selectedImportBatchId.value = importBatchId
  selectedAnalysis.value = null
  isLoadingAnalysis.value = true
  try {
    selectedAnalysis.value = await getImportBatchAnalysis(importBatchId)
  } catch (error) {
    toast.add({
      title: 'Failed to load analysis',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
    selectedImportBatchId.value = null
  } finally {
    isLoadingAnalysis.value = false
  }
}

async function loadDatabaseSummary(): Promise<void> {
  if (isLoadingDatabaseSummary.value) return
  isLoadingDatabaseSummary.value = true
  try {
    databaseSummary.value = await getDatabaseSummary()
  } catch (error) {
    toast.add({
      title: 'Failed to load database summary',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isLoadingDatabaseSummary.value = false
  }
}

async function onExportDatabaseZip(): Promise<void> {
  if (isDownloadingDatabaseZip.value) return
  isDownloadingDatabaseZip.value = true
  try {
    const payload = await downloadDatabaseZip()
    triggerDownload(payload.blob, payload.filename || 'pharmaflow_database.zip')
    toast.add({
      title: 'Export started',
      description: 'The database ZIP download has started.',
      color: 'success'
    })
  } catch (error) {
    toast.add({
      title: 'ZIP export failed',
      description: error instanceof Error ? error.message : 'Please try again.',
      color: 'error'
    })
  } finally {
    isDownloadingDatabaseZip.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadImportActivity(true), loadDatabaseSummary()])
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
        <UCollapsible v-model:open="importOpen" class="space-y-3">
          <UButton
            class="group w-full justify-between"
            color="neutral"
            variant="outline"
            trailing-icon="i-lucide-chevron-down"
            :ui="{
              trailingIcon: 'group-data-[state=open]:rotate-180 transition-transform duration-200'
            }"
            label="Importation"
          />

          <template #content>
            <UCard>
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">Upload File</h2>
                </div>
              </template>

              <UFileUpload
                v-model="selectedFile"
                :accept="acceptedFileTypes"
                :disabled="isImporting"
                :interactive="false"
                variant="area"
                label="Drag and drop your file"
                description="Supported format: .xlsx"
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

              <div class="mt-4 flex items-center gap-3">
                <UButton
                  label="Import File"
                  icon="i-lucide-upload"
                  color="primary"
                  :loading="isImporting"
                  :disabled="isImporting"
                  @click="onImportFile"
                />
                <span class="text-sm text-dimmed">Supported format: .xlsx</span>
              </div>
            </UCard>

            <UCard>
              <template #header>
                <h2 class="text-base font-semibold text-highlighted">Import Activity</h2>
              </template>

              <div v-if="isLoadingImportActivity && !importActivity.length" class="space-y-3">
                <USkeleton class="h-10 w-full" />
                <USkeleton class="h-10 w-full" />
                <USkeleton class="h-10 w-full" />
              </div>

              <div v-else-if="!importActivity.length" class="text-sm text-dimmed">
                No imports found yet.
              </div>

              <div v-else class="space-y-3">
                <div
                  v-for="batch in importActivity"
                  :key="batch.id"
                  class="rounded-md border border-default px-4 py-3"
                >
                  <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                    <div class="min-w-0">
                      <p class="truncate text-sm font-medium text-highlighted">{{ batch.file_name }}</p>
                      <p class="text-xs text-dimmed">Imported at {{ formatDate(batch.imported_at) }}</p>
                    </div>
                  </div>
                </div>

                <div v-if="hasMoreImports" class="pt-1">
                  <UButton
                    label="More"
                    color="neutral"
                    variant="outline"
                    size="sm"
                    :loading="isLoadingImportActivity"
                    @click="loadImportActivity(false)"
                  />
                </div>
              </div>
            </UCard>

            <UCard v-if="selectedImportBatchId">
              <template #header>
                <h2 class="text-base font-semibold text-highlighted">Analysis</h2>
              </template>

              <div v-if="isLoadingAnalysis" class="space-y-3">
                <USkeleton class="h-12 w-full" />
                <USkeleton class="h-24 w-full" />
                <USkeleton class="h-32 w-full" />
              </div>

              <div v-else-if="selectedAnalysis" class="space-y-5">
                <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">File name</p>
                    <p class="text-sm font-semibold text-highlighted break-all">{{ selectedAnalysis.file_name }}</p>
                  </div>
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">File size</p>
                    <p class="text-sm font-semibold text-highlighted">{{ formatBytes(selectedAnalysis.file_size) }}</p>
                  </div>
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">Rows</p>
                    <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.rows_count }}</p>
                  </div>
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">Columns</p>
                    <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.columns_count }}</p>
                  </div>
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">Duplicate idarticulo references</p>
                    <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.duplicated_idarticulo_count }}</p>
                  </div>
                  <div class="rounded-md border border-default p-3">
                    <p class="text-xs text-dimmed">Total empty values</p>
                    <p class="text-sm font-semibold text-highlighted">{{ selectedAnalysis.total_empty_values }}</p>
                  </div>
                </div>

                <div class="space-y-2">
                  <p class="text-sm font-medium text-highlighted">Rejected columns</p>
                  <div class="rounded-md border border-default p-3">
                    <div class="flex flex-wrap gap-2">
                      <UBadge
                        v-for="column in selectedAnalysis.rejected_columns"
                        :key="`rejected-column-${column}`"
                        color="warning"
                        variant="subtle"
                      >
                        {{ column }}
                      </UBadge>
                      <span v-if="!selectedAnalysis.rejected_columns.length" class="text-sm text-dimmed">
                        No rejected columns.
                      </span>
                    </div>
                  </div>
                </div>

                <div class="space-y-2">
                  <p class="text-sm font-medium text-highlighted">Rejected rows</p>
                  <div class="grid gap-3 sm:grid-cols-3">
                    <div class="rounded-md border border-default p-3">
                      <p class="text-xs text-dimmed">Rows with missing idarticulo and Article</p>
                      <p class="text-sm font-semibold text-highlighted">
                        {{ rejectedMissingIdarticuloAndArticleCount }}
                      </p>
                    </div>
                    <div class="rounded-md border border-default p-3">
                      <p class="text-xs text-dimmed">Rows with missing idarticulo</p>
                      <p class="text-sm font-semibold text-highlighted">
                        {{ rejectedMissingIdarticuloCount }}
                      </p>
                    </div>
                    <div class="rounded-md border border-default p-3">
                      <p class="text-xs text-dimmed">Rows with missing Article</p>
                      <p class="text-sm font-semibold text-highlighted">
                        {{ rejectedMissingArticleCount }}
                      </p>
                    </div>
                  </div>
                </div>

                <div class="space-y-2">
                  <p class="text-sm font-medium text-highlighted">Detected columns</p>
                  <div class="rounded-md border border-default p-3">
                    <div v-if="!selectedAnalysis.missing_values_by_column.length" class="text-sm text-dimmed">
                      No detected columns metadata available.
                    </div>
                    <div v-else class="flex flex-wrap gap-2">
                      <UBadge
                        v-for="row in selectedAnalysis.missing_values_by_column"
                        :key="`missing-${row.column}`"
                        color="neutral"
                        variant="subtle"
                      >
                        {{ row.column }} :: {{ row.missing_count }}
                      </UBadge>
                    </div>
                  </div>
                </div>
              </div>
            </UCard>
          </template>
        </UCollapsible>

        <UCollapsible v-model:open="exportOpen" class="space-y-3">
          <UButton
            class="group w-full justify-between"
            color="neutral"
            variant="outline"
            trailing-icon="i-lucide-chevron-down"
            :ui="{
              trailingIcon: 'group-data-[state=open]:rotate-180 transition-transform duration-200'
            }"
            label="Exportation"
          />

          <template #content>
            <UCard>
              <template #header>
                <div class="flex flex-wrap items-center justify-between gap-3">
                  <h2 class="text-base font-semibold text-highlighted">PostgreSQL Database Summary</h2>
                  <UButton
                    label="Export PostgreSQL database as ZIP"
                    icon="i-lucide-download"
                    color="primary"
                    :loading="isDownloadingDatabaseZip"
                    @click="onExportDatabaseZip"
                  />
                </div>
              </template>

              <div v-if="isLoadingDatabaseSummary" class="space-y-3">
                <USkeleton class="h-10 w-full" />
                <USkeleton class="h-10 w-full" />
                <USkeleton class="h-10 w-full" />
              </div>

              <div v-else-if="!databaseSummary.length" class="text-sm text-dimmed">
                No table metadata available.
              </div>

              <div v-else class="overflow-x-auto rounded-md border border-default">
                <table class="min-w-full divide-y divide-default text-sm">
                  <thead class="bg-elevated">
                    <tr>
                      <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Table</th>
                      <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Columns</th>
                      <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Rows</th>
                      <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-dimmed">Column list</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-default">
                    <tr
                      v-for="row in databaseSummary"
                      :key="row.table_name"
                    >
                      <td class="px-3 py-2 text-muted">{{ row.table_name }}</td>
                      <td class="px-3 py-2 text-muted">{{ row.columns_count }}</td>
                      <td class="px-3 py-2 text-muted">{{ row.rows_count }}</td>
                      <td class="px-3 py-2 text-muted">{{ row.columns.join(', ') }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </UCard>
          </template>
        </UCollapsible>
      </div>
    </template>
  </UDashboardPanel>
</template>
