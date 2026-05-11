<template>
  <UDashboardPanel id="replenishment">
    <template #header>
      <UDashboardNavbar title="Replenishment">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="grid gap-4 md:grid-cols-2">
        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Safety Stock</h2>
          </template>
          <p class="text-sm text-dimmed">
            This module is planned. It will support safety-stock setup for central pharmacy inventory.
          </p>
        </UCard>

        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Reorder Point</h2>
          </template>
          <p class="text-sm text-dimmed">
            This module is planned. It will support reorder-point review and replenishment prioritization.
          </p>
        </UCard>
      </div>
    </template>
  </UDashboardPanel>
</template>
