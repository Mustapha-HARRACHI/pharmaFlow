<template>
  <UDashboardPanel id="alerts">
    <template #header>
      <UDashboardNavbar title="Alerts">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="grid gap-4 md:grid-cols-2">
        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Shortage Risk Alerts</h2>
          </template>
          <p class="text-sm text-dimmed">
            This module is planned. It will highlight items requiring early stockout attention.
          </p>
        </UCard>

        <UCard>
          <template #header>
            <h2 class="text-base font-semibold text-highlighted">Expiration Risk Alerts</h2>
          </template>
          <p class="text-sm text-dimmed">
            This module is planned. It will prioritize lots with elevated expiry exposure.
          </p>
        </UCard>
      </div>
    </template>
  </UDashboardPanel>
</template>
