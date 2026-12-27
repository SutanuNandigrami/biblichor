<script setup lang="ts">
/**
 * Settings hub with three tabs, replacing the old scatter of
 * top-level pages:
 *   - Delivery:    Kindle recipient, SMTP, Send-to-Kindle, Pushover
 *   - Acquisition: scraper chain + credentials, scoring weights
 *   - System:      schedule, setup checklist, logs
 * The active tab lives in ?tab= so legacy routes (/scrapers,
 * /schedule, …) can redirect straight to the right place and links
 * are shareable/bookmarkable.
 */
import { computed } from "vue"
import { useRoute, useRouter } from "vue-router"
import DeliverySettings from "@/components/settings/DeliverySettings.vue"
import ScrapersPage from "@/pages/ScrapersPage.vue"
import ScoringPage from "@/pages/ScoringPage.vue"
import SchedulePage from "@/pages/SchedulePage.vue"
import SetupPage from "@/pages/SetupPage.vue"
import LogsPage from "@/pages/LogsPage.vue"

const TABS = [
  { id: "delivery", label: "Delivery" },
  { id: "acquisition", label: "Acquisition" },
  { id: "system", label: "System" },
] as const

type TabId = (typeof TABS)[number]["id"]

const route = useRoute()
const router = useRouter()

const activeTab = computed<TabId>(() => {
  const raw = route.query.tab
  return TABS.some((t) => t.id === raw) ? (raw as TabId) : "delivery"
})

function selectTab(id: TabId) {
  router.replace({ path: "/settings", query: id === "delivery" ? {} : { tab: id } })
}
</script>

<template>
  <div>
    <div class="px-4 md:px-6 pt-4 md:pt-6">
      <h1 class="text-2xl font-semibold tracking-tight">Settings</h1>
      <div
        class="mt-3 inline-flex rounded-lg border border-border bg-card p-1 gap-1"
        role="tablist"
        aria-label="Settings sections"
      >
        <button
          v-for="tab in TABS"
          :key="tab.id"
          type="button"
          role="tab"
          :aria-selected="activeTab === tab.id"
          :class="[
            'px-3.5 py-1.5 rounded-md text-sm font-medium transition-colors',
            activeTab === tab.id
              ? 'bg-primary text-primary-foreground'
              : 'text-muted-foreground hover:text-foreground hover:bg-accent/40',
          ]"
          @click="selectTab(tab.id)"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>

    <DeliverySettings v-if="activeTab === 'delivery'" />
    <template v-else-if="activeTab === 'acquisition'">
      <ScrapersPage />
      <ScoringPage />
    </template>
    <template v-else>
      <SchedulePage />
      <SetupPage />
      <LogsPage />
    </template>
  </div>
</template>
