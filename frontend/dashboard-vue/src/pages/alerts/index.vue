<template>
  <UDashboardPanel id="alerts">
    <template #header>
      <UDashboardNavbar title="Risques">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="grid gap-4 md:grid-cols-2">
        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Risque de rupture</h2>
          </template>
          <p class="text-sm text-dimmed">
            Ce module préparera la surveillance des articles exposés à une rupture de stock.
          </p>
        </UCard>

        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Risque de péremption</h2>
          </template>
          <p class="text-sm text-dimmed">
            Ce module préparera la priorisation des lots avec une exposition élevée à la péremption.
          </p>
        </UCard>
      </div>
    </template>
  </UDashboardPanel>
</template>
