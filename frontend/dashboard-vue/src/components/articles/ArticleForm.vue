<script setup lang="ts">
import type { FormError } from '@nuxt/ui'
import { computed, reactive, watch } from 'vue'

export interface ArticleFormState {
  his_article_id: string
  name: string
  family_code: string
  lot: string
  date_permp: string
  date_1er_entree: string
  stock: string
  pareto_classification: string
  atc: string
  cold_chain: boolean
  is_active: boolean
}

const props = withDefaults(defineProps<{
  initialState: ArticleFormState
  loading?: boolean
  submitLabel?: string
  showActive?: boolean
}>(), {
  loading: false,
  submitLabel: 'Save',
  showActive: false
})

const emit = defineEmits<{
  submit: [payload: ArticleFormState]
}>()

const state = reactive<ArticleFormState>({ ...props.initialState })
const allowedFamilyCodes = new Set(['900', '901'])
const allowedPareto = new Set(['A', 'B', 'C'])

const todayIso = computed(() => {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
})

function asText(value: unknown): string {
  if (value == null) return ''
  return String(value).trim()
}

function normalizeDate(value: unknown): string | null {
  if (value == null) return null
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
  return null
}

watch(() => props.initialState, (value) => {
  Object.assign(state, value)
}, { deep: true })

function validate(state: ArticleFormState): FormError[] {
  const errors: FormError[] = []
  const familyCode = asText(state.family_code)
  const stock = asText(state.stock)
  const pareto = state.pareto_classification.trim().toUpperCase()
  const firstEntryDate = normalizeDate(state.date_1er_entree)

  if (!allowedFamilyCodes.has(familyCode)) {
    errors.push({ name: 'family_code', message: 'Family Code must be 900 or 901.' })
  }

  if (state.date_1er_entree && !firstEntryDate) {
    errors.push({ name: 'date_1er_entree', message: 'Date 1er entree format is invalid.' })
  } else if (firstEntryDate && firstEntryDate > todayIso.value) {
    errors.push({ name: 'date_1er_entree', message: 'Date 1er entree cannot be after today.' })
  }

  if (!allowedPareto.has(pareto)) {
    errors.push({ name: 'pareto_classification', message: 'Pareto must be A, B, or C.' })
  }

  if (!stock) {
    errors.push({ name: 'stock', message: 'Stock is required.' })
  } else {
    const parsedStock = Number(stock)
    if (!Number.isInteger(parsedStock) || parsedStock <= 0) {
      errors.push({ name: 'stock', message: 'Stock must be a positive integer.' })
    }
  }

  return errors
}

function onSubmit() {
  state.family_code = asText(state.family_code)
  state.stock = asText(state.stock)
  state.date_permp = normalizeDate(state.date_permp) || ''
  state.date_1er_entree = normalizeDate(state.date_1er_entree) || ''
  state.pareto_classification = state.pareto_classification.trim().toUpperCase()
  emit('submit', { ...state })
}
</script>

<template>
  <UForm :state="state" :validate="validate" class="space-y-4" @submit="onSubmit">
    <div class="grid gap-4 md:grid-cols-2">
      <UFormField label="HIS Id" name="his_article_id" required>
        <UInput v-model="state.his_article_id" placeholder="e.g. 120045" />
      </UFormField>

      <UFormField label="Name" name="name" required>
        <UInput v-model="state.name" placeholder="Article name" />
      </UFormField>

      <UFormField label="Family Code" name="family_code">
        <UInput v-model="state.family_code" type="number" step="1" min="900" max="901" />
      </UFormField>

      <UFormField label="Batch" name="lot">
        <UInput v-model="state.lot" />
      </UFormField>

      <UFormField label="Date permp" name="date_permp">
        <UInput v-model="state.date_permp" type="date" />
      </UFormField>

      <UFormField label="Date 1er entree" name="date_1er_entree">
        <UInput v-model="state.date_1er_entree" type="date" :max="todayIso" />
      </UFormField>

      <UFormField label="Stock" name="stock">
        <UInput v-model="state.stock" type="number" step="1" min="1" />
      </UFormField>

      <UFormField label="Pareto" name="pareto_classification">
        <USelect
          v-model="state.pareto_classification"
          :items="[
            { label: 'A', value: 'A' },
            { label: 'B', value: 'B' },
            { label: 'C', value: 'C' }
          ]"
          class="select-readable"
        />
      </UFormField>

      <UFormField label="ATC" name="atc">
        <UInput v-model="state.atc" placeholder="ATC code" />
      </UFormField>

      <UFormField label="Cold Chain" name="cold_chain">
        <USwitch v-model="state.cold_chain" />
      </UFormField>

      <UFormField v-if="showActive" label="Active" name="is_active">
        <USwitch v-model="state.is_active" />
      </UFormField>
    </div>

    <div class="flex items-center justify-end gap-2 pt-2">
      <UButton type="submit" :loading="loading" :disabled="loading" icon="i-lucide-save" :label="submitLabel" />
    </div>
  </UForm>
</template>
