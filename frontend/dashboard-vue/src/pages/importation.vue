<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { useDataAvailability } from '../composables/useDataAvailability'
import { importFile } from '../services/importExportApi'
import type { ImportAnalysisSummary, ImportClass } from '../types'

interface ImportClassOption {
  value: ImportClass
  title: string
  subtitle: string
  icon: string
}

interface AnalysisCard {
  label: string
  value: string
  tone?: 'default' | 'success' | 'warning' | 'error'
  icon?: string
}

interface ColumnInspectionItem {
  label: string
  missingCount: number
  tone: 'success' | 'warning' | 'error'
}

const selectedClass = ref<ImportClass>('articles')
const selectedFile = ref<File | null>(null)
const isUploading = ref(false)
const isDragging = ref(false)
const progress = ref(0)
const fileInput = ref<HTMLInputElement | null>(null)
const importSummary = ref<ImportAnalysisSummary | null>(null)
const feedbackMessage = ref('')
const feedbackTone = ref<'success' | 'warning' | 'error' | 'info'>('info')
const { hasArticles, refreshDataAvailability } = useDataAvailability()

const acceptedFileTypes = '.xlsx'
const invalidFormatMessage = 'Format invalide. Seuls les fichiers .xlsx sont acceptés.'
const importArticlesFirstMessage = 'Veuillez d’abord importer la classe Articles avant d’importer la classe Consommation.'

const templateUrl = computed(() =>
  selectedClass.value === 'articles'
    ? '/templates/model_db_articles.xlsx'
    : '/templates/model_db_consommations.xlsx'
)

const importClasses: ImportClassOption[] = [
  {
    value: 'articles',
    title: 'Articles',
    subtitle: 'Gestion du référentiel et de la base de données hospitalière',
    icon: 'i-lucide-archive'
  },
  {
    value: 'consommations',
    title: 'Consommations',
    subtitle: 'Historique des dispensations et mouvements',
    icon: 'i-lucide-activity'
  }
]

const articleRequirements = [
  'Id Articulo',
  'Articulo',
  'Stock',
  'Prix',
  'Lot',
  'Date peremption',
  'DCI',
  'Famille code',
  'Depot'
]

const consumptionRequirements = ['Famille Code', 'Date Consommation', 'Article', 'Qte']

const expectedColumnsByClass: Record<ImportClass, string[]> = {
  articles: articleRequirements,
  consommations: consumptionRequirements
}

const selectedFileName = computed(() => selectedFile.value?.name ?? '')
const isConsommationBlocked = computed(() => selectedClass.value === 'consommations' && !hasArticles.value)
const canImport = computed(() => Boolean(selectedFile.value) && !isUploading.value && !isConsommationBlocked.value)
const progressText = computed(() => (isUploading.value ? 'Import en cours...' : 'En attente du fichier'))
const hasAnalysis = computed(() => Boolean(importSummary.value))
const summaryErrors = computed(() => importSummary.value?.errors ?? [])

const analysisCards = computed<AnalysisCard[]>(() => {
  const summary = importSummary.value

  const cards: AnalysisCard[] = [
    { label: 'Nom du fichier', value: summary?.file_name ?? '—' },
    { label: 'Taille', value: summary ? formatBytes(summary.file_size_bytes) : '—' },
    { label: 'Lignes totales', value: summary ? formatNumber(summary.rows_total) : '—' },
    { label: 'Colonnes', value: summary ? formatNumber(summary.columns_total) : '—' },
    { label: 'Doublons', value: summary ? formatNumber(summary.duplicates_count) : '—', tone: 'warning' },
    { label: 'Cellules vides', value: summary ? formatNumber(summary.empty_cells_count) : '—', tone: 'warning' },
    {
      label: 'Lignes acceptées',
      value: summary ? formatNumber(summary.rows_accepted) : '—',
      tone: 'success',
      icon: 'i-lucide-circle-check'
    },
    {
      label: 'Lignes rejetées',
      value: summary ? formatNumber(summary.rows_rejected) : '—',
      tone: summary && summary.rows_rejected > 0 ? 'error' : 'default',
      icon: summary && summary.rows_rejected > 0 ? 'i-lucide-triangle-alert' : undefined
    }
  ]

  if (summary?.import_class === 'consommations') {
    cards.push(
      {
        label: 'Lignes insérées',
        value: formatNumber(summary.rows_inserted_or_updated),
        tone: 'success',
        icon: 'i-lucide-database'
      },
      {
        label: 'Lignes ignorées',
        value: formatNumber(summary.rows_ignored),
        tone: summary.rows_ignored > 0 ? 'warning' : 'default'
      },
      {
        label: 'Articles reconnus',
        value: formatNumber(summary.recognized_articles_count),
        tone: 'success'
      },
      {
        label: 'Articles non reconnus',
        value: formatNumber(summary.unrecognized_articles_count),
        tone: summary.unrecognized_articles_count > 0 ? 'error' : 'default',
        icon: summary.unrecognized_articles_count > 0 ? 'i-lucide-triangle-alert' : undefined
      }
    )
  }

  return cards
})

const columnInspection = computed<ColumnInspectionItem[]>(() => {
  const summary = importSummary.value
  if (!summary) return []

  const expectedColumns = new Set(expectedColumnsByClass[selectedClass.value].map(normalizeColumnName))

  return summary.columns.map((column) => {
    const count = column.empty_count + column.null_count + column.invalid_count
    const isExpected = expectedColumns.has(normalizeColumnName(column.name))
    const hasProblem = count > 0

    return {
      label: column.name,
      missingCount: count,
      tone: getColumnTone({ isExpected, isPresent: column.present, hasProblem })
    }
  })
})

watch(selectedClass, () => {
  clearSelectedFile()
  resetImportState()
  isUploading.value = false
})

function selectImportClass(value: ImportClass): void {
  if (value === 'consommations' && !hasArticles.value) {
    feedbackTone.value = 'warning'
    feedbackMessage.value = importArticlesFirstMessage
    return
  }
  selectedClass.value = value
}

function openFileDialog(): void {
  if (isConsommationBlocked.value) {
    feedbackTone.value = 'warning'
    feedbackMessage.value = importArticlesFirstMessage
    return
  }
  fileInput.value?.click()
}

function setSelectedFile(file: File | undefined): void {
  if (!file) return
  resetImportState()
  selectedFile.value = file
  if (!isXlsxFile(file)) {
    feedbackTone.value = 'error'
    feedbackMessage.value = invalidFormatMessage
  }
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  setSelectedFile(input.files?.[0])
}

function onDrop(event: DragEvent): void {
  isDragging.value = false
  setSelectedFile(event.dataTransfer?.files[0])
}

async function onImportFile(): Promise<void> {
  if (!selectedFile.value || isUploading.value) return
  if (isConsommationBlocked.value) {
    feedbackTone.value = 'warning'
    feedbackMessage.value = importArticlesFirstMessage
    return
  }
  if (!isXlsxFile(selectedFile.value)) {
    feedbackTone.value = 'error'
    feedbackMessage.value = invalidFormatMessage
    return
  }

  isUploading.value = true
  progress.value = getWaitingProgress()
  feedbackTone.value = 'info'
  feedbackMessage.value = 'Import du fichier en cours...'

  try {
    const response = await importFile(selectedClass.value, selectedFile.value)
    importSummary.value = response.summary
    progress.value = 100

    if (response.success) {
      feedbackTone.value = response.summary.rows_rejected > 0 ? 'warning' : 'success'
      feedbackMessage.value = response.summary.rows_rejected > 0
        ? 'Import terminé avec avertissements.'
        : 'Import terminé avec succès.'
      await refreshDataAvailability()
    } else {
      feedbackTone.value = 'error'
      feedbackMessage.value = response.summary.message || "L'import a échoué."
    }
  } catch (error) {
    feedbackTone.value = 'error'
    feedbackMessage.value = error instanceof Error ? error.message : 'Impossible de contacter le serveur.'
    progress.value = 0
  } finally {
    isUploading.value = false
  }
}

function resetImportState(): void {
  importSummary.value = null
  feedbackMessage.value = ''
  feedbackTone.value = 'info'
  progress.value = 0
}

function clearSelectedFile(): void {
  selectedFile.value = null
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

function isXlsxFile(file: File): boolean {
  return file.name.toLowerCase().endsWith('.xlsx')
}

function getWaitingProgress(): number {
  return Math.floor(Math.random() * 21) + 20
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('fr-FR').format(value)
}

function formatBytes(bytes: number): string {
  if (bytes <= 0) return '0 o'
  const units = ['o', 'Ko', 'Mo', 'Go']
  let size = bytes
  let unitIndex = 0

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex += 1
  }

  return `${size.toFixed(unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`
}

function normalizeColumnName(value: string): string {
  return value.trim().toLowerCase()
}

function getColumnTone({
  isExpected,
  isPresent,
  hasProblem
}: {
  isExpected: boolean
  isPresent: boolean
  hasProblem: boolean
}): ColumnInspectionItem['tone'] {
  if (!isExpected || !isPresent) {
    return 'error'
  }

  if (hasProblem) {
    return 'warning'
  }

  return 'success'
}

function getAnalysisCardClasses(tone: AnalysisCard['tone'] = 'default'): string {
  const classes = {
    default: 'border-default bg-default text-highlighted',
    success: 'border-primary/35 bg-primary/5 text-primary',
    warning: 'border-warning/35 bg-warning/5 text-warning',
    error: 'border-error/40 bg-error/5 text-error'
  }

  return classes[tone]
}

function getColumnBadgeClasses(tone: ColumnInspectionItem['tone']): string {
  const classes = {
    success: 'bg-primary/15 text-primary',
    warning: 'bg-warning/15 text-warning',
    error: 'bg-error/15 text-error'
  }

  return classes[tone]
}

function getFeedbackClasses(): string {
  const classes = {
    success: 'border-primary/30 bg-primary/10 text-primary',
    warning: 'border-warning/30 bg-warning/10 text-warning',
    error: 'border-error/30 bg-error/10 text-error',
    info: 'border-default bg-elevated text-muted'
  }

  return classes[feedbackTone.value]
}

onMounted(refreshDataAvailability)
</script>

<template>
  <UDashboardPanel id="importation">
    <template #header>
      <UDashboardNavbar title="Collecte des besoins">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="mx-auto w-full max-w-[88rem] select-none space-y-8 px-1 sm:px-2 xl:px-4">
        <section class="grid gap-4 md:grid-cols-2">
          <button
            v-for="importClass in importClasses"
            :key="importClass.value"
            type="button"
            class="relative cursor-pointer rounded-xl border p-5 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/70 hover:bg-primary/5 hover:shadow-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            :class="[
              selectedClass === importClass.value
                ? 'border-primary bg-primary/10 shadow-sm'
                : 'border-default bg-default',
              importClass.value === 'consommations' && !hasArticles
                ? 'cursor-not-allowed opacity-55 hover:translate-y-0 hover:border-default hover:bg-default hover:shadow-none'
                : ''
            ]"
            :aria-disabled="importClass.value === 'consommations' && !hasArticles"
            @click="selectImportClass(importClass.value)"
          >
            <UIcon
              :name="importClass.icon"
              class="mb-3 size-5"
              :class="selectedClass === importClass.value ? 'text-primary' : 'text-muted'"
            />
            <div class="space-y-1">
              <h2 class="text-base font-semibold text-highlighted">
                {{ importClass.title }}
              </h2>
              <p class="text-xs text-muted">
                {{ importClass.subtitle }}
              </p>
              <p
                v-if="importClass.value === 'consommations' && !hasArticles"
                class="mt-2 text-xs font-semibold text-warning"
              >
                Importez d’abord la classe Articles.
              </p>
            </div>
            <span
              v-if="selectedClass === importClass.value"
              class="absolute right-4 top-4 inline-flex size-5 items-center justify-center rounded-full bg-primary text-white"
            >
              <UIcon name="i-lucide-check" class="size-3.5" />
            </span>
          </button>
        </section>

        <section class="grid gap-8 xl:grid-cols-[minmax(0,1fr)_24rem]">
          <div class="space-y-6">
            <div class="space-y-4">
              <div class="flex flex-wrap items-center justify-between gap-3">
                <h2 class="text-lg font-semibold text-highlighted">
                  Fichier source
                </h2>
                <a
                  :href="templateUrl"
                  class="inline-flex cursor-pointer items-center gap-1.5 text-xs font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  download
                >
                  <UIcon name="i-lucide-download" class="size-4" />
                  Télécharger le modèle Excel (.xlsx)
                </a>
              </div>

              <div
                class="flex min-h-72 flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-all duration-200"
                :class="isDragging
                  ? 'scale-[1.01] border-primary bg-primary/10 shadow-md'
                  : 'border-primary bg-primary/5'"
                @dragenter.prevent="isDragging = true"
                @dragover.prevent="isDragging = true"
                @dragleave.prevent="isDragging = false"
                @drop.prevent="onDrop"
              >
                <input
                  ref="fileInput"
                  class="hidden"
                  type="file"
                  :accept="acceptedFileTypes"
                  @change="onFileChange"
                >
                <div class="mb-5 inline-flex size-16 items-center justify-center rounded-full bg-primary/15 text-primary">
                  <UIcon name="i-lucide-file-up" class="size-8" />
                </div>
                <h3 class="text-lg font-semibold text-highlighted">
                  Glissez-déposez votre fichier Excel ici
                </h3>
                <p class="mt-2 text-sm text-muted">
                  Seuls les fichiers .xlsx sont acceptés.
                </p>
                <UButton
                  class="mt-6 cursor-pointer"
                  color="primary"
                  variant="outline"
                  size="sm"
                  label="Sélectionner un fichier"
                  :disabled="isUploading || isConsommationBlocked"
                  @click="openFileDialog"
                />
                <p v-if="selectedFileName" class="mt-3 text-xs font-medium text-primary">
                  {{ selectedFileName }}
                </p>
                <p v-if="selectedFileName && !selectedFileName.toLowerCase().endsWith('.xlsx')" class="mt-2 text-xs font-semibold text-error">
                  {{ invalidFormatMessage }}
                </p>
              </div>
            </div>

            <div class="rounded-xl border border-default bg-default p-4 shadow-sm">
              <div class="flex flex-col gap-4 sm:flex-row sm:items-center">
                <UButton
                  class="cursor-pointer justify-center sm:min-w-52"
                  color="primary"
                  icon="i-lucide-rocket"
                  label="Importer le fichier"
                  :loading="isUploading"
                  :disabled="!canImport"
                  @click="onImportFile"
                />
                <div class="min-w-0 flex-1 space-y-2">
                  <div class="flex items-center justify-between gap-4 text-xs font-semibold">
                    <span class="text-muted">{{ progressText }}</span>
                    <span class="text-primary">{{ progress }}%</span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-primary/15">
                    <div class="h-full rounded-full bg-primary" :style="{ width: `${progress}%` }" />
                  </div>
                </div>
              </div>
              <div
                v-if="feedbackMessage"
                class="mt-4 rounded-lg border px-3 py-2 text-sm font-medium"
                :class="getFeedbackClasses()"
              >
                {{ feedbackMessage }}
              </div>
              <div
                v-if="summaryErrors.length"
                class="mt-3 rounded-lg border border-warning/25 bg-warning/5 px-3 py-2 text-sm text-muted"
              >
                <p class="font-semibold text-warning">
                  Détails du traitement
                </p>
                <ul class="mt-2 list-disc space-y-1 ps-5">
                  <li
                    v-for="error in summaryErrors"
                    :key="`${error.column ?? 'global'}-${error.row_number ?? 'all'}-${error.message}`"
                  >
                    {{ error.message }}
                  </li>
                </ul>
              </div>
            </div>
          </div>

          <aside class="rounded-xl border border-default bg-default p-5 shadow-sm">
            <div class="mb-4 flex items-start gap-2">
              <UIcon name="i-lucide-circle-alert" class="mt-0.5 size-5 text-warning" />
              <div>
                <h2 class="text-lg font-semibold text-highlighted">
                  Prérequis obligatoires
                </h2>
                <p class="mt-3 text-sm text-muted">
                  Votre fichier (.xlsx) doit impérativement contenir les colonnes suivantes.
                </p>
              </div>
            </div>

            <div class="space-y-5">
              <div>
                <h3 class="mb-2 text-xs font-bold uppercase tracking-wide text-muted">
                  Articles
                </h3>
                <div class="flex flex-wrap gap-2">
                  <span
                    v-for="requirement in articleRequirements"
                    :key="requirement"
                    class="rounded-md border border-warning/40 bg-warning/10 px-2.5 py-1 text-xs font-semibold text-warning"
                  >
                    {{ requirement }}
                  </span>
                </div>
              </div>

              <div>
                <h3 class="mb-2 text-xs font-bold uppercase tracking-wide text-muted">
                  Consommations
                </h3>
                <div class="flex flex-wrap gap-2">
                  <span
                    v-for="requirement in consumptionRequirements"
                    :key="requirement"
                    class="rounded-md border border-warning/40 bg-warning/10 px-2.5 py-1 text-xs font-semibold text-warning"
                  >
                    {{ requirement }}
                  </span>
                </div>
              </div>
            </div>
          </aside>
        </section>

        <section class="space-y-4">
          <h2 class="text-lg font-semibold text-highlighted">
            Analyse de l'import
          </h2>
          <p v-if="!hasAnalysis" class="text-sm text-muted">
            Aucune analyse disponible. Sélectionnez un fichier Excel puis lancez l'import.
          </p>
          <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div
              v-for="card in analysisCards"
              :key="card.label"
              class="rounded-lg border p-4 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
              :class="getAnalysisCardClasses(card.tone)"
            >
              <p class="text-xs font-semibold text-muted">
                {{ card.label }}
              </p>
              <div class="mt-2 flex items-center gap-1.5">
                <UIcon v-if="card.icon" :name="card.icon" class="size-4" />
                <p class="text-lg font-bold">
                  {{ card.value }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <section class="rounded-xl border border-default bg-default p-5 shadow-sm">
          <h2 class="text-lg font-semibold text-highlighted">
            Inspection des colonnes
          </h2>
          <p v-if="!columnInspection.length" class="mt-3 text-sm text-muted">
            Les colonnes détectées apparaîtront après l'import.
          </p>
          <div v-else class="mt-4 flex flex-wrap gap-2">
            <span
              v-for="column in columnInspection"
              :key="column.label"
              class="rounded-full px-3 py-1 text-xs font-bold transition-colors duration-200 hover:opacity-90"
              :class="getColumnBadgeClasses(column.tone)"
            >
              {{ column.label }}::{{ column.missingCount }}
            </span>
          </div>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>
