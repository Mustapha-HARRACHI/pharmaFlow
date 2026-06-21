<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Sécurité"
      description="Gestion de la sécurité de votre compte pharmaFlow."
      variant="naked"
    />

    <UPageCard
      title="Mot de passe"
      description="La modification du mot de passe sera disponible après l’ajout de l’endpoint de sécurité."
      variant="subtle"
    >
      <UButton
        label="Modifier le mot de passe"
        icon="i-lucide-key-round"
        color="neutral"
        disabled
        class="w-fit"
      />
    </UPageCard>
  </div>
</template>
