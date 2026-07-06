<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  createArticleCommercial,
  deleteArticleImage,
  getArticleDetail,
  getArticleOptions,
  listArticleCommercials,
  resolveArticleImageUrl,
  updateArticleCommercial,
  updateArticleDetail,
  uploadArticleImage,
  type ArticleCommercialLine,
  type ArticleDepotOption,
  type ArticleDetail,
  type ArticleFamilyBasicOption,
  type ArticleUpdatePayload,
  type CommercialCreatePayload,
  type CommercialUpdatePayload
} from '../../services/articlesApi'

interface ArticleEditForm {
  dci: string
  nomenclature: string
  famille_code: number | undefined
  description: string
  chaine_froid: boolean
  active: boolean
}

interface CommercialEditorForm {
  idarticulo: string
  articulo: string
  stock: string
  prix: string
  code_depot: number | undefined
  lot: string
  date_peremption: string
}

const route = useRoute('/articles/[id].edit')
const router = useRouter()
const toast = useToast()

const articleId = computed(() => Number(route.params.id))
const detail = ref<ArticleDetail | null>(null)
const commercials = ref<ArticleCommercialLine[]>([])
const families = ref<ArticleFamilyBasicOption[]>([])
const depots = ref<ArticleDepotOption[]>([])
const isLoading = ref(true)
const isSavingArticle = ref(false)
const isSavingCommercial = ref(false)
const loadError = ref('')
const articleErrors = ref<string[]>([])
const commercialErrors = ref<string[]>([])
const editorMode = ref<'create' | 'edit' | null>(null)
const editingIdarticulo = ref<number | null>(null)
const selectedImage = ref<File | null>(null)
const selectedImagePreview = ref('')
const imageInput = ref<HTMLInputElement | null>(null)
const removeCurrentImage = ref(false)
const imageLoadFailed = ref(false)

const articleForm = reactive<ArticleEditForm>({
  dci: '',
  nomenclature: '',
  famille_code: undefined,
  description: '',
  chaine_froid: false,
  active: true
})

const commercialForm = reactive<CommercialEditorForm>({
  idarticulo: '',
  articulo: '',
  stock: '',
  prix: '',
  code_depot: undefined,
  lot: '',
  date_peremption: ''
})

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

const subtitle = computed(() =>
  detail.value?.nomenclature || `Article ${articleId.value}`
)

const editorTitle = computed(() =>
  editorMode.value === 'edit' ? 'Modifier la ligne commerciale' : 'Ajouter une ligne commerciale'
)
const currentImageSrc = computed(() => (
  removeCurrentImage.value ? '' : resolveArticleImageUrl(detail.value?.image_path)
))
const selectedImageName = computed(() => selectedImage.value?.name || 'Aucune nouvelle image sélectionnée')

function asText(value: unknown): string {
  if (value == null) return ''
  return String(value).trim()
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

function resetCommercialEditor(): void {
  commercialForm.idarticulo = ''
  commercialForm.articulo = ''
  commercialForm.stock = ''
  commercialForm.prix = ''
  commercialForm.code_depot = undefined
  commercialForm.lot = ''
  commercialForm.date_peremption = ''
  editingIdarticulo.value = null
  editorMode.value = null
  commercialErrors.value = []
}

function applyDetail(article: ArticleDetail): void {
  detail.value = article
  articleForm.dci = article.dci
  articleForm.nomenclature = article.nomenclature
  articleForm.famille_code = article.famille_code
  articleForm.description = article.description || ''
  articleForm.chaine_froid = article.chaine_froid
  articleForm.active = article.active
  commercials.value = article.commercials
  removeCurrentImage.value = false
  imageLoadFailed.value = false
}

async function reloadCommercials(): Promise<void> {
  commercials.value = await listArticleCommercials(articleId.value)
}

async function loadPage(): Promise<void> {
  if (!Number.isFinite(articleId.value) || articleId.value <= 0) {
    loadError.value = 'Impossible de charger l’article.'
    isLoading.value = false
    return
  }

  isLoading.value = true
  loadError.value = ''
  try {
    const [article, options] = await Promise.all([
      getArticleDetail(articleId.value),
      getArticleOptions()
    ])
    families.value = options.families
    depots.value = options.depots
    applyDetail(article)
  } catch (error) {
    loadError.value = 'Impossible de charger l’article.'
    toast.add({
      title: 'Impossible de charger l’article.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isLoading.value = false
  }
}

function validateArticle(): string[] {
  const errors: string[] = []
  if (!asText(articleForm.nomenclature)) errors.push('Nomenclature obligatoire.')
  if (articleForm.famille_code == null) errors.push('Famille obligatoire.')
  return errors
}

function validateCommercial(): string[] {
  const errors: string[] = []
  if (editorMode.value === 'create' && toPositiveInteger(commercialForm.idarticulo) == null) {
    errors.push('Id Articulo obligatoire.')
  }
  if (!asText(commercialForm.articulo)) errors.push('Article commercial obligatoire.')
  if (toPositiveInteger(commercialForm.stock) == null) errors.push('Stock invalide.')
  if (toPositiveNumber(commercialForm.prix) == null) errors.push('Prix invalide.')
  if (commercialForm.code_depot == null) errors.push('Dépôt obligatoire.')
  if (commercialForm.date_peremption && commercialForm.date_peremption < todayIso.value) {
    errors.push('Date de péremption déjà dépassée.')
  }
  return errors
}

function articlePayload(): ArticleUpdatePayload {
  return {
    dci: asText(articleForm.dci) || null,
    nomenclature: asText(articleForm.nomenclature),
    famille_code: Number(articleForm.famille_code),
    description: asText(articleForm.description) || null,
    chaine_froid: articleForm.chaine_froid,
    active: articleForm.active
  }
}

function revokeSelectedImagePreview(): void {
  if (selectedImagePreview.value) {
    URL.revokeObjectURL(selectedImagePreview.value)
    selectedImagePreview.value = ''
  }
}

function onImageSelected(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  revokeSelectedImagePreview()
  selectedImage.value = file
  removeCurrentImage.value = false
  if (file) {
    selectedImagePreview.value = URL.createObjectURL(file)
  }
}

function clearSelectedImage(): void {
  selectedImage.value = null
  revokeSelectedImagePreview()
  if (imageInput.value) {
    imageInput.value.value = ''
  }
}

function openImageDialog(): void {
  imageInput.value?.click()
}

function markImageForRemoval(): void {
  clearSelectedImage()
  removeCurrentImage.value = true
  imageLoadFailed.value = false
}

function commercialCreatePayload(): CommercialCreatePayload {
  return {
    idarticulo: Number(commercialForm.idarticulo),
    articulo: asText(commercialForm.articulo),
    stock: Number(commercialForm.stock),
    prix: Number(commercialForm.prix),
    code_depot: Number(commercialForm.code_depot),
    lot: asText(commercialForm.lot) || null,
    date_peremption: commercialForm.date_peremption || null
  }
}

function commercialUpdatePayload(): CommercialUpdatePayload {
  return {
    articulo: asText(commercialForm.articulo),
    stock: Number(commercialForm.stock),
    prix: Number(commercialForm.prix),
    code_depot: Number(commercialForm.code_depot),
    lot: asText(commercialForm.lot) || null,
    date_peremption: commercialForm.date_peremption || null
  }
}

async function saveArticle(): Promise<void> {
  articleErrors.value = validateArticle()
  if (articleErrors.value.length) return

  isSavingArticle.value = true
  try {
    await updateArticleDetail(articleId.value, articlePayload())
    if (selectedImage.value) {
      await uploadArticleImage(articleId.value, selectedImage.value)
      clearSelectedImage()
    } else if (removeCurrentImage.value && detail.value?.image_path) {
      await deleteArticleImage(articleId.value)
    }
    const updated = await getArticleDetail(articleId.value)
    applyDetail(updated)
    toast.add({
      title: 'Article mis à jour avec succès.',
      color: 'success'
    })
  } catch (error) {
    toast.add({
      title: 'Impossible de mettre à jour l’article.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isSavingArticle.value = false
  }
}

function openCreateCommercial(): void {
  resetCommercialEditor()
  editorMode.value = 'create'
  commercialForm.articulo = articleForm.nomenclature
}

function openEditCommercial(line: ArticleCommercialLine): void {
  editorMode.value = 'edit'
  editingIdarticulo.value = line.idarticulo
  commercialForm.idarticulo = String(line.idarticulo)
  commercialForm.articulo = line.articulo
  commercialForm.stock = String(line.stock)
  commercialForm.prix = String(line.prix)
  commercialForm.code_depot = line.code_depot
  commercialForm.lot = line.lot || ''
  commercialForm.date_peremption = line.date_peremption || ''
  commercialErrors.value = []
}

async function saveCommercial(): Promise<void> {
  if (!editorMode.value) return
  commercialErrors.value = validateCommercial()
  if (commercialErrors.value.length) return

  isSavingCommercial.value = true
  try {
    if (editorMode.value === 'create') {
      await createArticleCommercial(articleId.value, commercialCreatePayload())
      toast.add({
        title: 'Ligne commerciale ajoutée.',
        color: 'success'
      })
    } else if (editingIdarticulo.value != null) {
      await updateArticleCommercial(articleId.value, editingIdarticulo.value, commercialUpdatePayload())
      toast.add({
        title: 'Ligne commerciale mise à jour.',
        color: 'success'
      })
    }
    await reloadCommercials()
    resetCommercialEditor()
  } catch (error) {
    toast.add({
      title: 'Impossible d’enregistrer la ligne commerciale.',
      description: error instanceof Error ? error.message : 'Veuillez réessayer.',
      color: 'error'
    })
  } finally {
    isSavingCommercial.value = false
  }
}

onMounted(async () => {
  await loadPage()
})

onBeforeUnmount(() => {
  revokeSelectedImagePreview()
})
</script>

<template>
  <UDashboardPanel id="article-edit" class="select-none">
    <template #header>
      <UDashboardNavbar title="Modifier article">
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
          <UBadge color="success" variant="soft" class="w-fit">Gestion article</UBadge>
          <h1 class="text-2xl font-semibold text-highlighted">Modifier article</h1>
          <p class="max-w-3xl text-sm text-muted select-text">{{ subtitle }}</p>
        </div>

        <div v-if="isLoading" class="rounded-xl border border-default bg-white p-6 shadow-sm">
          <div class="mb-4 flex items-center gap-3 text-sm text-muted">
            <UIcon name="i-lucide-loader-circle" class="size-4 animate-spin" />
            Chargement de l’article...
          </div>
          <div class="grid gap-3 md:grid-cols-2">
            <USkeleton class="h-10 w-full" />
            <USkeleton class="h-10 w-full" />
            <USkeleton class="h-10 w-full md:col-span-2" />
          </div>
        </div>

        <UAlert
          v-else-if="loadError"
          color="error"
          variant="soft"
          icon="i-lucide-circle-alert"
          title="Impossible de charger l’article."
          description="Vérifiez l’identifiant puis réessayez."
        />

        <div v-else class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
          <div class="space-y-6">
            <UCard class="border border-default bg-white shadow-sm transition-all duration-200 hover:shadow-md">
              <template #header>
                <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">Informations article</h2>
                    <p class="mt-1 text-sm text-muted">Modifier l’identité normalisée et les statuts.</p>
                  </div>
                  <UBadge :color="articleForm.active ? 'success' : 'neutral'" variant="soft">
                    {{ articleForm.active ? 'Actif' : 'Inactif' }}
                  </UBadge>
                </div>
              </template>

              <UAlert
                v-if="articleErrors.length"
                color="error"
                variant="soft"
                icon="i-lucide-circle-alert"
                title="Veuillez corriger l’article."
                :description="articleErrors.join(' ')"
                class="mb-4"
              />

              <div class="grid gap-4 md:grid-cols-2">
                <UFormField label="DCI" name="dci">
                  <UInput v-model="articleForm.dci" class="select-text" />
                </UFormField>

                <UFormField label="Famille" name="famille_code" required>
                  <USelect
                    v-model="articleForm.famille_code"
                    :items="familyItems"
                    placeholder="Sélectionner une famille"
                    class="select-readable"
                  />
                </UFormField>

                <UFormField label="Nomenclature" name="nomenclature" required>
                  <UInput v-model="articleForm.nomenclature" class="select-text" />
                </UFormField>

                <div class="rounded-lg border border-default bg-muted/20 p-4 transition-all duration-200">
                  <div class="flex items-center justify-between gap-4">
                    <div>
                      <p class="text-sm font-medium text-highlighted">Chaîne froid</p>
                      <p class="text-xs text-muted">Article sensible à la température.</p>
                    </div>
                    <USwitch v-model="articleForm.chaine_froid" />
                  </div>
                </div>

                <UFormField label="Description" name="description" class="md:col-span-2">
                  <UTextarea
                    v-model="articleForm.description"
                    placeholder="Saisir une description technique ou métier de l’article…"
                    :rows="4"
                    class="w-full select-text"
                  />
                </UFormField>

                <UFormField label="Image article" name="image" class="md:col-span-2">
                  <div class="rounded-lg border border-default bg-muted/10 p-4">
                    <div class="grid gap-4 lg:grid-cols-[12rem_minmax(0,1fr)]">
                      <div class="flex h-32 items-center justify-center overflow-hidden rounded-lg border border-default bg-default">
                        <img
                          v-if="selectedImagePreview"
                          :src="selectedImagePreview"
                          alt="Nouvelle image article"
                          class="h-full w-full object-contain"
                        >
                        <img
                          v-else-if="currentImageSrc && !imageLoadFailed"
                          :src="currentImageSrc"
                          :alt="articleForm.nomenclature || 'Image article'"
                          class="h-full w-full object-contain"
                          @error="imageLoadFailed = true"
                        >
                        <div v-else class="flex flex-col items-center gap-2 text-center text-muted">
                          <UIcon name="i-lucide-image-off" class="size-7" />
                          <span class="text-xs font-medium">Aucune image disponible</span>
                        </div>
                      </div>

                      <div class="flex min-w-0 flex-col justify-center gap-3">
                        <div>
                          <p class="truncate text-sm font-medium text-highlighted">
                            {{ selectedImageName }}
                          </p>
                          <p class="mt-1 text-xs text-muted">
                            Formats acceptés : PNG, JPG, JPEG ou WEBP. Taille max : 5 Mo.
                          </p>
                          <p v-if="removeCurrentImage" class="mt-1 text-xs font-medium text-warning">
                            L’image actuelle sera supprimée à l’enregistrement.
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
                            label="Retirer la sélection"
                            icon="i-lucide-x"
                            color="neutral"
                            variant="ghost"
                            @click="clearSelectedImage"
                          />
                          <UButton
                            v-if="detail?.image_path && !removeCurrentImage"
                            label="Supprimer l’image"
                            icon="i-lucide-trash-2"
                            color="error"
                            variant="ghost"
                            @click="markImageForRemoval"
                          />
                        </div>
                      </div>
                    </div>

                    <input
                      ref="imageInput"
                      type="file"
                      accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
                      class="hidden"
                      @change="onImageSelected"
                    >
                  </div>
                </UFormField>

                <div class="rounded-lg border border-default bg-muted/20 p-4 transition-all duration-200">
                  <div class="flex items-center justify-between gap-4">
                    <div>
                      <p class="text-sm font-medium text-highlighted">Actif</p>
                      <p class="text-xs text-muted">Visible dans les workflows courants.</p>
                    </div>
                    <USwitch v-model="articleForm.active" />
                  </div>
                </div>
              </div>

              <div class="mt-6 flex justify-end">
                <UButton
                  label="Enregistrer les modifications"
                  icon="i-lucide-save"
                  color="success"
                  :loading="isSavingArticle"
                  class="transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
                  @click="saveArticle"
                />
              </div>
            </UCard>

            <UCard class="border border-default bg-white shadow-sm transition-all duration-200 hover:shadow-md">
              <template #header>
                <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">Lignes commerciales liées</h2>
                    <p class="mt-1 text-sm text-muted">Stock, prix, lot, dépôt et péremption.</p>
                  </div>
                  <UButton
                    label="Ajouter une ligne commerciale"
                    icon="i-lucide-plus"
                    color="success"
                    variant="soft"
                    class="transition-all duration-200 hover:-translate-y-0.5"
                    @click="openCreateCommercial"
                  />
                </div>
              </template>

              <div v-if="!commercials.length" class="rounded-lg border border-dashed border-default p-8 text-center">
                <UIcon name="i-lucide-package-open" class="mx-auto mb-3 size-8 text-muted" />
                <p class="text-sm font-medium text-highlighted">Aucune ligne commerciale liée.</p>
              </div>

              <div v-else class="overflow-x-auto">
                <table class="w-full min-w-[860px] text-left text-sm">
                  <thead class="border-b border-default text-xs uppercase text-muted">
                    <tr>
                      <th class="px-3 py-3 font-medium">Id Articulo</th>
                      <th class="px-3 py-3 font-medium">Articulo</th>
                      <th class="px-3 py-3 font-medium">Stock</th>
                      <th class="px-3 py-3 font-medium">Prix</th>
                      <th class="px-3 py-3 font-medium">Lot</th>
                      <th class="px-3 py-3 font-medium">Date péremption</th>
                      <th class="px-3 py-3 font-medium">Dépôt</th>
                      <th class="px-3 py-3 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="line in commercials"
                      :key="line.idarticulo"
                      class="border-b border-default/70 transition-colors duration-200 hover:bg-muted/30"
                    >
                      <td class="px-3 py-3 font-medium text-highlighted select-text">{{ line.idarticulo }}</td>
                      <td class="px-3 py-3 text-highlighted select-text">{{ line.articulo }}</td>
                      <td class="px-3 py-3">{{ line.stock }}</td>
                      <td class="px-3 py-3">{{ formatPrice(line.prix) }}</td>
                      <td class="px-3 py-3 select-text">{{ line.lot || '—' }}</td>
                      <td class="px-3 py-3">{{ line.date_peremption || '—' }}</td>
                      <td class="px-3 py-3">{{ line.depot_label || line.code_depot }}</td>
                      <td class="px-3 py-3 text-right">
                        <UButton
                          label="Modifier"
                          icon="i-lucide-pencil"
                          color="neutral"
                          variant="ghost"
                          size="sm"
                          @click="openEditCommercial(line)"
                        />
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </UCard>

            <UCard
              v-if="editorMode"
              class="border border-default bg-white shadow-sm transition-all duration-200 hover:shadow-md"
            >
              <template #header>
                <div class="flex items-center justify-between gap-4">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">{{ editorTitle }}</h2>
                    <p class="mt-1 text-sm text-muted">Les champs stock, prix et dépôt sont obligatoires.</p>
                  </div>
                  <UButton icon="i-lucide-x" color="neutral" variant="ghost" @click="resetCommercialEditor" />
                </div>
              </template>

              <UAlert
                v-if="commercialErrors.length"
                color="error"
                variant="soft"
                icon="i-lucide-circle-alert"
                title="Veuillez corriger la ligne commerciale."
                :description="commercialErrors.join(' ')"
                class="mb-4"
              />

              <div class="grid gap-4 md:grid-cols-3">
                <UFormField label="Id Articulo" required>
                  <UInput
                    v-model="commercialForm.idarticulo"
                    type="number"
                    min="1"
                    :disabled="editorMode === 'edit'"
                    class="select-text"
                  />
                </UFormField>

                <UFormField label="Article commercial" required class="md:col-span-2">
                  <UInput v-model="commercialForm.articulo" class="select-text" />
                </UFormField>

                <UFormField label="Stock" required>
                  <UInput v-model="commercialForm.stock" type="number" min="1" step="1" />
                </UFormField>

                <UFormField label="Prix" required>
                  <UInput v-model="commercialForm.prix" type="number" min="0.01" step="0.01" />
                </UFormField>

                <UFormField label="Dépôt" required>
                  <USelect v-model="commercialForm.code_depot" :items="depotItems" placeholder="Sélectionner" class="select-readable" />
                </UFormField>

                <UFormField label="Lot">
                  <UInput v-model="commercialForm.lot" class="select-text" />
                </UFormField>

                <UFormField label="Date péremption">
                  <UInput v-model="commercialForm.date_peremption" type="date" :min="todayIso" />
                </UFormField>
              </div>

              <div class="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <UButton label="Annuler" color="neutral" variant="outline" @click="resetCommercialEditor" />
                <UButton
                  label="Enregistrer la ligne"
                  color="success"
                  icon="i-lucide-save"
                  :loading="isSavingCommercial"
                  class="transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
                  @click="saveCommercial"
                />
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
                  <p class="text-muted">Id Article</p>
                  <p class="font-medium text-highlighted select-text">{{ articleId }}</p>
                </div>
                <div>
                  <p class="text-muted">Nomenclature</p>
                  <p class="font-medium text-highlighted select-text">{{ articleForm.nomenclature || '—' }}</p>
                </div>
                <div>
                  <p class="text-muted">Image article</p>
                  <p class="font-medium text-highlighted">
                    {{ detail?.image_path && !removeCurrentImage ? 'Image enregistrée' : 'Aucune image' }}
                  </p>
                </div>
                <div>
                  <p class="text-muted">Lignes commerciales</p>
                  <p class="font-medium text-highlighted">{{ commercials.length }}</p>
                </div>
                <div class="flex flex-wrap gap-2">
                  <UBadge :color="articleForm.chaine_froid ? 'info' : 'neutral'" variant="soft">
                    {{ articleForm.chaine_froid ? 'Chaîne froid' : 'Non froid' }}
                  </UBadge>
                  <UBadge :color="articleForm.active ? 'success' : 'neutral'" variant="soft">
                    {{ articleForm.active ? 'Actif' : 'Inactif' }}
                  </UBadge>
                </div>
              </div>
            </UCard>
          </aside>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
