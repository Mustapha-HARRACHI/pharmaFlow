<route lang="yaml">
meta:
  layout: auth
</route>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useHead } from '@unhead/vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuth } from '../composables/useAuth'

useHead({
  title: 'Connexion | pharmaFlow'
})

const router = useRouter()
const route = useRoute()
const auth = useAuth()

const identifier = ref('')
const password = ref('')
const keepSessionActive = ref(false)
const showPassword = ref(false)
const validationError = ref('')

const sessionExpiredMessage = computed(() =>
  route.query.sessionExpired === '1'
    ? 'Session expirée après 30 minutes d’inactivité.'
    : ''
)
const displayedError = computed(() =>
  validationError.value || auth.error.value || sessionExpiredMessage.value
)

function getPostLoginDestination(): string {
  const redirect = route.query.redirect
  return typeof redirect === 'string'
    && redirect.startsWith('/')
    && !redirect.startsWith('//')
    ? redirect
    : '/'
}

async function submitLogin(): Promise<void> {
  validationError.value = ''
  const normalizedIdentifier = identifier.value.trim()

  if (!normalizedIdentifier || !password.value) {
    validationError.value = 'Renseignez votre identifiant et votre mot de passe.'
    return
  }

  try {
    await auth.login(
      normalizedIdentifier,
      password.value,
      keepSessionActive.value
    )
    await router.replace(getPostLoginDestination())
  } catch {
    // The composable exposes a safe user-facing error.
  }
}
</script>

<template>
  <main class="login-page">
    <div class="login-grid" aria-hidden="true" />
    <div class="login-glow login-glow-left" aria-hidden="true" />
    <div class="login-glow login-glow-right" aria-hidden="true" />

    <div class="medical-symbols" aria-hidden="true">
      <div class="medical-symbol medical-symbol-cross">
        <UIcon name="i-lucide-cross" />
      </div>
      <div class="medical-symbol medical-symbol-pill">
        <UIcon name="i-lucide-pill" />
      </div>
      <div class="medical-symbol medical-symbol-heart">
        <UIcon name="i-lucide-heart-pulse" />
      </div>
      <div class="medical-symbol medical-symbol-brain">
        <UIcon name="i-lucide-brain-circuit" />
      </div>
      <div class="medical-symbol medical-symbol-chart">
        <UIcon name="i-lucide-chart-no-axes-combined" />
      </div>
    </div>

    <section class="login-card" aria-labelledby="login-title">
      <header class="login-brand">
        <div class="brand-mark" aria-hidden="true">
          <UIcon name="i-lucide-stethoscope" />
        </div>
        <div>
          <h1 id="login-title">
            pharmaFlow
          </h1>
          <p>Central Pharmacy Intelligence Platform</p>
        </div>
      </header>

      <div class="login-intro">
        <span class="login-intro-icon" aria-hidden="true">
          <UIcon name="i-lucide-shield-check" />
        </span>
        <div>
          <strong>Espace professionnel sécurisé</strong>
          <span>Connectez-vous avec votre compte pharmaFlow.</span>
        </div>
      </div>

      <form class="login-form" @submit.prevent="submitLogin">
        <div class="field-group">
          <label for="identifier">Identifiant</label>
          <span class="field-helper">Nom d'utilisateur ou email</span>
          <UInput
            id="identifier"
            v-model="identifier"
            type="text"
            autocomplete="username"
            placeholder="Saisissez votre identifiant"
            icon="i-lucide-user-round"
            size="xl"
            autofocus
            class="w-full"
            :disabled="auth.isLoading.value"
            :ui="{ base: 'login-input' }"
          />
        </div>

        <div class="field-group">
          <label for="password">Mot de passe</label>
          <UInput
            id="password"
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            autocomplete="current-password"
            placeholder="Saisissez votre mot de passe"
            icon="i-lucide-lock-keyhole"
            size="xl"
            class="w-full"
            :disabled="auth.isLoading.value"
            :ui="{ base: 'login-input pe-12' }"
          >
            <template #trailing>
              <UButton
                type="button"
                color="neutral"
                variant="link"
                size="sm"
                :icon="showPassword ? 'i-lucide-eye-off' : 'i-lucide-eye'"
                :aria-label="showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'"
                :disabled="auth.isLoading.value"
                @click="showPassword = !showPassword"
              />
            </template>
          </UInput>
        </div>

        <label class="session-option">
          <input
            v-model="keepSessionActive"
            type="checkbox"
            :disabled="auth.isLoading.value"
          >
          <span>Garder la session active</span>
        </label>

        <div
          v-if="displayedError"
          class="login-error"
          role="alert"
          aria-live="polite"
        >
          <UIcon name="i-lucide-circle-alert" aria-hidden="true" />
          <span>{{ displayedError }}</span>
        </div>

        <UButton
          type="submit"
          label="Se connecter"
          icon="i-lucide-log-in"
          size="xl"
          block
          :loading="auth.isLoading.value"
          :disabled="auth.isLoading.value"
          class="login-submit"
        />
      </form>

      <footer class="login-footer">
        <UIcon name="i-lucide-lock-keyhole" aria-hidden="true" />
        <span>Accès sécurisé réservé au personnel autorisé.</span>
      </footer>
    </section>

    <p class="login-copyright">
      pharmaFlow · Intelligence pharmaceutique hospitalière
    </p>
  </main>
</template>

<style scoped>
.login-page {
  position: relative;
  display: grid;
  min-height: 100dvh;
  place-items: center;
  overflow: hidden;
  padding: 2rem 1rem 4rem;
  color: #10213c;
  background:
    radial-gradient(circle at 18% 20%, rgb(255 255 255 / 92%) 0 10%, transparent 32%),
    radial-gradient(circle at 72% 30%, rgb(224 244 255 / 88%) 0 12%, transparent 34%),
    linear-gradient(135deg, #f5faff 0%, #e4f3ff 43%, #87cef8 76%, #168ee0 100%);
  isolation: isolate;
}

.login-page::before,
.login-page::after {
  position: absolute;
  z-index: -1;
  content: '';
  border-radius: 9999px;
  border: 1px solid rgb(255 255 255 / 42%);
}

.login-page::before {
  width: min(52rem, 75vw);
  aspect-ratio: 1;
  right: -18rem;
  top: -22rem;
  box-shadow:
    0 0 0 5rem rgb(255 255 255 / 5%),
    0 0 0 11rem rgb(255 255 255 / 4%);
}

.login-page::after {
  width: min(44rem, 75vw);
  aspect-ratio: 1;
  left: -20rem;
  bottom: -25rem;
  box-shadow:
    0 0 0 4rem rgb(255 255 255 / 8%),
    0 0 0 10rem rgb(255 255 255 / 5%);
}

.login-grid {
  position: absolute;
  z-index: -2;
  inset: 0;
  opacity: 0.24;
  background-image:
    linear-gradient(rgb(255 255 255 / 55%) 1px, transparent 1px),
    linear-gradient(90deg, rgb(255 255 255 / 55%) 1px, transparent 1px);
  background-size: 72px 72px;
  mask-image: linear-gradient(to bottom, transparent 2%, black 32%, black 75%, transparent);
}

.login-glow {
  position: absolute;
  z-index: -1;
  width: 24rem;
  height: 24rem;
  border-radius: 9999px;
  filter: blur(45px);
  opacity: 0.38;
}

.login-glow-left {
  left: 4%;
  bottom: 4%;
  background: #fff;
}

.login-glow-right {
  right: 5%;
  top: 8%;
  background: #5bc9ff;
}

.medical-symbol {
  position: absolute;
  z-index: -1;
  display: grid;
  place-items: center;
  color: rgb(255 255 255 / 72%);
  border: 1px solid rgb(255 255 255 / 35%);
  background: rgb(255 255 255 / 10%);
  box-shadow: inset 0 1px 0 rgb(255 255 255 / 25%);
  backdrop-filter: blur(5px);
}

.medical-symbol :deep(svg) {
  width: 55%;
  height: 55%;
}

.medical-symbol-cross {
  top: 20%;
  left: 11%;
  width: 5.5rem;
  height: 5.5rem;
  border-radius: 1.5rem;
  transform: rotate(-8deg);
}

.medical-symbol-pill {
  left: 6%;
  bottom: 18%;
  width: 4.25rem;
  height: 4.25rem;
  border-radius: 9999px;
}

.medical-symbol-heart {
  right: 12%;
  top: 42%;
  width: 5.25rem;
  height: 5.25rem;
  border-radius: 1.5rem;
}

.medical-symbol-brain {
  right: 7%;
  top: 11%;
  width: 7rem;
  height: 7rem;
  border-radius: 2rem;
}

.medical-symbol-chart {
  right: 19%;
  bottom: 10%;
  width: 5rem;
  height: 5rem;
  border-radius: 1.5rem;
}

.login-card {
  width: min(100%, 34rem);
  padding: clamp(1.5rem, 4vw, 2.5rem);
  border: 1px solid rgb(255 255 255 / 82%);
  border-radius: 1.75rem;
  background: rgb(255 255 255 / 94%);
  box-shadow:
    0 2rem 5rem rgb(19 78 126 / 22%),
    0 0.35rem 1.25rem rgb(16 61 98 / 10%),
    inset 0 1px 0 #fff;
  backdrop-filter: blur(22px);
}

.login-brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.9rem;
  text-align: left;
}

.brand-mark {
  display: grid;
  width: 3.5rem;
  height: 3.5rem;
  flex: 0 0 auto;
  place-items: center;
  color: #087ed5;
  border-radius: 1rem;
  background: linear-gradient(145deg, #eff9ff, #d8f0ff);
  box-shadow: inset 0 0 0 1px rgb(27 137 211 / 13%);
}

.brand-mark :deep(svg) {
  width: 2.25rem;
  height: 2.25rem;
}

.login-brand h1 {
  color: #0d1f3a;
  font-size: clamp(2rem, 7vw, 2.75rem);
  font-weight: 800;
  letter-spacing: -0.055em;
  line-height: 1;
}

.login-brand p {
  margin-top: 0.55rem;
  color: #5d7598;
  font-size: 0.95rem;
  line-height: 1.35;
}

.login-intro {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  margin: 1.8rem 0;
  padding: 1rem;
  border: 1px solid #deebf5;
  border-radius: 1rem;
  background: linear-gradient(135deg, #f8fbfe, #f1f8fd);
}

.login-intro-icon {
  display: grid;
  width: 2.8rem;
  height: 2.8rem;
  flex: 0 0 auto;
  place-items: center;
  color: #087ed5;
  border-radius: 9999px;
  background: #e0f2fe;
}

.login-intro-icon :deep(svg) {
  width: 1.4rem;
  height: 1.4rem;
}

.login-intro strong,
.login-intro span {
  display: block;
}

.login-intro strong {
  color: #183153;
  font-size: 0.94rem;
}

.login-intro div > span {
  margin-top: 0.15rem;
  color: #667d9c;
  font-size: 0.8rem;
}

.login-form {
  display: grid;
  gap: 1.2rem;
}

.field-group {
  display: grid;
  gap: 0.5rem;
}

.field-group label {
  color: #173154;
  font-size: 0.9rem;
  font-weight: 650;
}

.field-helper {
  margin-top: -0.35rem;
  color: #7d90aa;
  font-size: 0.75rem;
}

:deep(.login-input) {
  min-height: 3.25rem;
  border-color: #cddceb;
  color: #16304f;
  background: #fbfdff;
  box-shadow: 0 1px 2px rgb(24 63 94 / 4%);
}

:deep(.login-input:focus) {
  border-color: #168de2;
  box-shadow: 0 0 0 3px rgb(22 141 226 / 13%);
}

.session-option {
  display: inline-flex;
  width: fit-content;
  align-items: center;
  gap: 0.65rem;
  color: #405a7c;
  font-size: 0.88rem;
  cursor: pointer;
  user-select: none;
}

.session-option input {
  width: 1.05rem;
  height: 1.05rem;
  accent-color: #087ed5;
}

.session-option:has(input:disabled) {
  cursor: wait;
  opacity: 0.65;
}

.login-error {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  padding: 0.75rem 0.85rem;
  color: #b42318;
  border: 1px solid #fecaca;
  border-radius: 0.8rem;
  background: #fff5f5;
  font-size: 0.84rem;
}

.login-error :deep(svg) {
  flex: 0 0 auto;
}

:deep(.login-submit) {
  min-height: 3.35rem;
  color: #fff;
  border: 0;
  background: linear-gradient(135deg, #087ed5, #0a94e8);
  box-shadow: 0 0.65rem 1.35rem rgb(8 126 213 / 24%);
  font-weight: 750;
}

:deep(.login-submit:hover:not(:disabled)) {
  background: linear-gradient(135deg, #066ebc, #087ed5);
  transform: translateY(-1px);
}

.login-footer {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  margin-top: 1.55rem;
  color: #7487a3;
  font-size: 0.78rem;
  text-align: center;
}

.login-copyright {
  position: absolute;
  bottom: 1.25rem;
  left: 50%;
  width: calc(100% - 2rem);
  color: rgb(15 69 110 / 66%);
  font-size: 0.72rem;
  text-align: center;
  transform: translateX(-50%);
}

@media (max-width: 760px) {
  .login-page {
    place-items: start center;
    padding-top: max(1rem, env(safe-area-inset-top));
    overflow-y: auto;
  }

  .medical-symbol {
    opacity: 0.4;
  }

  .medical-symbol-brain,
  .medical-symbol-chart,
  .medical-symbol-cross {
    display: none;
  }

  .login-card {
    margin-block: auto;
    border-radius: 1.35rem;
  }

  .login-brand {
    align-items: flex-start;
  }

  .brand-mark {
    width: 3rem;
    height: 3rem;
  }
}

@media (max-width: 420px) {
  .login-brand {
    gap: 0.65rem;
  }

  .login-brand h1 {
    font-size: 2rem;
  }

  .login-brand p {
    font-size: 0.78rem;
  }

  .login-intro {
    margin-block: 1.35rem;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .medical-symbol {
    animation: medical-float 7s ease-in-out infinite;
  }

  .medical-symbol-heart,
  .medical-symbol-chart {
    animation-delay: -3s;
  }

  @keyframes medical-float {
    0%,
    100% {
      translate: 0 0;
    }
    50% {
      translate: 0 -0.65rem;
    }
  }
}
</style>
