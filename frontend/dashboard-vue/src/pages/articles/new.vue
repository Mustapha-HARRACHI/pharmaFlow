<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  createArticle,
  getArticleOptions,
  uploadArticleImage,
  type ArticleCreatePayload,
  type ArticleDepotOption,
  type ArticleFamilyBasicOption,
  type CommercialCreatePayload
} from '../../services/articlesApi'

interface ArticleDraft {
  dci: string
  nomenclature: string
  famille_code: number | undefined
  description: string
  chaine_froid: boolean
}

interface CommercialDraft {
  uid: number
  idarticulo: string
  articulo: string
  stock: string
  prix: string
  code_depot: number | undefined
  lot: string
  date_peremption: string
}

const toast = useToast()
const router = useRouter()

const article = reactive<ArticleDraft>({
  dci: '',
  nomenclature: '',
  famille_code: undefined,
  description: '',
  chaine_froid: false
})

let nextCommercialUid = 1
const commercials = ref<CommercialDraft[]>([newCommercialDraft()])
const families = ref<ArticleFamilyBasicOption[]>([])
const depots = ref<ArticleDepotOption[]>([])
const errors = ref<string[]>([])
const isLoadingOptions = ref(true)
const isSaving = ref(false)
const selectedImage = ref<File | null>(null)
const articleImageInput = ref<HTMLInputElement | null>(null)

const todayIso = computed(() => {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
})

const familyItems = computed(() =>
  families.value.map((family) => ({
    label: family.label,
    value: family.famille_code
  }))
)

const depotItems = computed(() =>
  depots.value.map((depot) => ({
    label: `${depot.code_depot} - ${depot.depot}`,
    value: depot.code_depot
  }))
)

const selectedFamilyLabel = computed(() =>
  families.value.find((family) => family.famille_code === article.famille_code)?.label || 'Non sélectionnée'
)

const canSubmit = computed(() => !isSaving.value && !isLoadingOptions.value)
const selectedImageName = computed(() => selectedImage.value?.name || 'Aucune image sélectionnée')

function newCommercialDraft(): CommercialDraft {
  return {
    uid: nextCommercialUid++,
    idarticulo: '',
    articulo: '',
    stock: '',
    prix: '',
    code_depot: undefined,
    lot: '',
    date_peremption: ''
  }
}

function asText(value: unknown): string {
  if (value == null) return ''
  return String(value).trim()
}

function toPositiveInteger(value: string): number | null {
  const parsed = Number(value)
  if (!Number.isInteger(parsed) || parsed <= 0) return null
  return parsed
}

function toPositiveNumber(value: string): number | null {
  const parsed = Number(value)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  return parsed
}

function prefillCommercialArticle(line: CommercialDraft): void {
  if (!asText(line.articulo)) {
    line.articulo = article.nomenclature
  }
}

function addCommercialLine(): void {
  const line = newCommercialDraft()
  line.articulo = article.nomenclature
  commercials.value.push(line)
}

function removeCommercialLine(uid: number): void {
  if (commercials.value.length === 1) return
  commercials.value = commercials.value.filter((line) => line.uid !== uid)
}

function validateCommercial(line: CommercialDraft, index: number): string[] {
  const lineErrors: string[] = []
  const label = `Ligne ${index + 1}`

  if (toPositiveInteger(line.idarticulo) == null) lineErrors.push(`${label} : Id Articulo obligatoire.`)
  if (!asText(line.articulo)) lineErrors.push(`${label} : Article commercial obligatoire.`)
  if (toPositiveInteger(line.stock) == null) lineErrors.push(`${label} : Stock invalide.`)
  if (toPositiveNumber(line.prix) == null) lineErrors.push(`${label} : Prix invalide.`)
  if (line.code_depot == null) lineErrors.push(`${label} : Dépôt obligatoire.`)
  if (line.date_peremption && line.date_peremption < todayIso.value) {
    lineErrors.push(`${label} : Date de péremption déjà dépassée.`)
  }

  return lineErrors
}

function validate(): string[] {
  const nextErrors: string[] = []
  if (!asText(article.nomenclature)) nextErrors.push('Nomenclature obligatoire.')
  if (article.famille_code == null) nextErrors.push('Famille obligatoire.')
  if (!commercials.value.length) nextErrors.push('Au moins une ligne commerciale est obligatoire.')
  commercials.value.forEach((line, index) => nextErrors.push(...validateCommercial(line, index)))
  return nextErrors
}

function toCommercialPayload(line: CommercialDraft): CommercialCreatePayload {
  return {
    idarticulo: Number(line.idarticulo),
    articulo: asText(line.articulo),
    stock: Number(line.stock),
    prix: Number(line.prix),
    code_depot: Number(line.code_depot),
    lot: asText(line.lot) || null,
    date_peremption: line.date_peremption || null
  }
}

function toCreatePayload(): ArticleCreatePayload {
  return {
    article: {
      dci: asText(article.dci) || null,
      nomenclature: asText(article.nomenclature),
      famille_code: Number(article.famille_code),
      description: asText(article.description) || null,
      chaine_froid: article.chaine_froid
    },
    commercials: commercials.value.map(toCommercialPayload)
  }
}

function onImageSelected(event: Event): void {
  const input = event.target as HTMLInputElement
  selectedImage.value = input.files?.[0] ?? null
}

function clearSelectedImage(): void {
  selectedImage.value = null
  if (articleImageInput.value) {
    articleImageInput.value.value = ''
  }
}

function openImageDialog(): void {
  articleImageInput.value?.click()
}

async function loadOptions(): Promise<void> {
  isLoadingOptions.value = true
  try {
    const response = await getArticleOptions()
    families.value = response.families
    depots.value = response.depots
  } catch (error) {
    toast.add({
      title: 'Impossible de charger les options.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isLoadingOptions.value = false
  }
}

async function onSubmit(): Promise<void> {
  errors.value = validate()
  if (errors.value.length) return

  isSaving.value = true
  try {
    const created = await createArticle(toCreatePayload())
    if (selectedImage.value) {
      await uploadArticleImage(created.id_article, selectedImage.value)
    }
    toast.add({
      title: 'Article créé avec succès.',
      description: created.nomenclature,
      color: 'success'
    })
    await router.push(`/articles/${created.id_article}/edit`)
  } catch (error) {
    toast.add({
      title: 'Impossible de créer l’article.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isSaving.value = false
  }
}

onMounted(async () => {
  await loadOptions()
})
</script>

<template>
  <UDashboardPanel id="article-new" class="select-none">
    <template #header>
      <UDashboardNavbar title="Nouvel article">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            label="Retour aux articles"
            color="neutral"
            variant="outline"
            icon="i-lucide-arrow-left"
            class="transition-all duration-200 hover:-translate-y-0.5"
            @click="router.push('/articles')"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <div class="flex flex-col gap-2">
          <UBadge color="success" variant="soft" class="w-fit">Création centralisée</UBadge>
          <h1 class="text-2xl font-semibold text-highlighted">Nouvel article</h1>
          <p class="max-w-2xl text-sm text-muted">
            Créer un article logique avec au moins une ligne commerciale.
          </p>
        </div>

        <UAlert
          v-if="errors.length"
          color="error"
          variant="soft"
          icon="i-lucide-circle-alert"
          title="Veuillez corriger les champs indiqués."
          :description="errors.join(' ')"
        />

        <div class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div class="space-y-6">
            <UCard class="border border-default bg-white shadow-sm transition-all duration-200 hover:shadow-md">
              <template #header>
                <div class="flex items-start justify-between gap-4">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">Informations article</h2>
                    <p class="mt-1 text-sm text-muted">Identité normalisée utilisée par pharmaFlow.</p>
                  </div>
                  <UBadge color="neutral" variant="soft">Article logique</UBadge>
                </div>
              </template>

              <div class="grid gap-4 md:grid-cols-2">
                <UFormField label="DCI" name="dci">
                  <UInput v-model="article.dci" placeholder="Pas de Dci si vide" class="select-text" />
                </UFormField>

                <UFormField label="Famille" name="famille_code" required>
                  <USelect
                    v-model="article.famille_code"
                    :items="familyItems"
                    :loading="isLoadingOptions"
                    placeholder="Sélectionner une famille"
                    class="select-readable"
                  />
                </UFormField>

                <UFormField label="Nomenclature" name="nomenclature" required>
                  <UInput
                    v-model="article.nomenclature"
                    placeholder="Ex. ROULEAU STERILISATION 200MMX200M"
                    class="select-text"
                  />
                </UFormField>

                <div class="rounded-lg border border-default bg-muted/20 p-4 transition-all duration-200">
                  <div class="flex items-center justify-between gap-4">
                    <div>
                      <p class="text-sm font-medium text-highlighted">Chaîne froid</p>
                      <p class="text-xs text-muted">Marquer l’article comme sensible à la température.</p>
                    </div>
                    <USwitch v-model="article.chaine_froid" />
                  </div>
                </div>

                <UFormField label="Description" name="description" class="md:col-span-2">
                  <UTextarea
                    v-model="article.description"
                    placeholder="Saisir une description technique ou métier de l’article…"
                    :rows="4"
                    class="w-full select-text"
                  />
                </UFormField>

                <UFormField label="Image article" name="image" class="md:col-span-2">
                  <div class="rounded-lg border border-default bg-muted/10 p-4">
                    <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div class="min-w-0">
                        <p class="truncate text-sm font-medium text-highlighted">
                          {{ selectedImageName }}
                        </p>
                        <p class="mt-1 text-xs text-muted">
                          Formats acceptés : PNG, JPG, JPEG ou WEBP. Taille max : 5 Mo.
                        </p>
                      </div>
                      <div class="flex flex-wrap gap-2">
                        <UButton
                          label="Choisir une image"
                          icon="i-lucide-image-plus"
                          color="neutral"
                          variant="outline"
                          @click="openImageDialog"
                        />
                        <UButton
                          v-if="selectedImage"
                          label="Retirer"
                          icon="i-lucide-x"
                          color="neutral"
                          variant="ghost"
                          @click="clearSelectedImage"
                        />
                      </div>
                    </div>
                    <input
                      ref="articleImageInput"
                      type="file"
                      accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
                      class="hidden"
                      @change="onImageSelected"
                    >
                  </div>
                </UFormField>
              </div>
            </UCard>

            <UCard class="border border-default bg-white shadow-sm transition-all duration-200 hover:shadow-md">
              <template #header>
                <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">Lignes commerciales initiales</h2>
                    <p class="mt-1 text-sm text-muted">Stock réel, prix, lot, dépôt et péremption.</p>
                  </div>
                  <UButton
                    label="Ajouter une ligne"
                    icon="i-lucide-plus"
                    color="success"
                    variant="soft"
                    class="transition-all duration-200 hover:-translate-y-0.5"
                    @click="addCommercialLine"
                  />
                </div>
              </template>

              <div class="space-y-4">
                <div
                  v-for="(line, index) in commercials"
                  :key="line.uid"
                  class="rounded-lg border border-default bg-muted/10 p-4 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
                >
                  <div class="mb-4 flex items-center justify-between gap-3">
                    <div class="flex items-center gap-2">
                      <UBadge color="success" variant="soft">Ligne {{ index + 1 }}</UBadge>
                      <span class="text-sm text-muted">Commercial</span>
                    </div>
                    <UButton
                      v-if="commercials.length > 1"
                      icon="i-lucide-trash-2"
                      color="error"
                      variant="ghost"
                      aria-label="Retirer la ligne"
                      @click="removeCommercialLine(line.uid)"
                    />
                  </div>

                  <div class="grid gap-4 md:grid-cols-3">
                    <UFormField label="Id Articulo" required>
                      <UInput v-model="line.idarticulo" type="number" min="1" class="select-text" />
                    </UFormField>

                    <UFormField label="Article commercial" required class="md:col-span-2">
                      <UInput
                        v-model="line.articulo"
                        placeholder="Prérempli par la nomenclature si vide"
                        class="select-text"
                        @focus="prefillCommercialArticle(line)"
                      />
                    </UFormField>

                    <UFormField label="Stock" required>
                      <UInput v-model="line.stock" type="number" min="1" step="1" />
                    </UFormField>

                    <UFormField label="Prix" required>
                      <UInput v-model="line.prix" type="number" min="0.01" step="0.01" />
                    </UFormField>

                    <UFormField label="Dépôt" required>
                      <USelect
                        v-model="line.code_depot"
                        :items="depotItems"
                        :loading="isLoadingOptions"
                        placeholder="Sélectionner"
                        class="select-readable"
                      />
                    </UFormField>

                    <UFormField label="Lot">
                      <UInput v-model="line.lot" class="select-text" />
                    </UFormField>

                    <UFormField label="Date péremption">
                      <UInput v-model="line.date_peremption" type="date" :min="todayIso" />
                    </UFormField>
                  </div>
                </div>
              </div>
            </UCard>
          </div>

          <aside class="space-y-4 xl:sticky xl:top-4 xl:self-start">
            <UCard class="border border-default bg-white shadow-sm">
              <template #header>
                <h2 class="text-base font-semibold text-highlighted">Résumé</h2>
              </template>
              <div class="space-y-4 text-sm">
                <div>
                  <p class="text-muted">Famille</p>
                  <p class="font-medium text-highlighted select-text">{{ selectedFamilyLabel }}</p>
                </div>
                <div>
                  <p class="text-muted">Lignes commerciales</p>
                  <p class="font-medium text-highlighted">{{ commercials.length }}</p>
                </div>
                <div>
                  <p class="text-muted">Chaîne froid</p>
                  <UBadge :color="article.chaine_froid ? 'info' : 'neutral'" variant="soft">
                    {{ article.chaine_froid ? 'Oui' : 'Non' }}
                  </UBadge>
                </div>
              </div>
            </UCard>

            <UButton
              block
              size="lg"
              color="success"
              icon="i-lucide-save"
              label="Créer l’article"
              :loading="isSaving"
              :disabled="!canSubmit"
              class="transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
              @click="onSubmit"
            />
          </aside>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
