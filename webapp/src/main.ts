import { createApp } from "vue"
import { createPinia } from "pinia"
import { createRouter, createWebHistory } from "vue-router"

import App from "./App.vue"
import { registerSW } from 'virtual:pwa-register'
import "./styles/app.css"
import { applyTint, readSavedTint } from "@/composables/useTint"

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/dashboard" },
    { path: "/dashboard", name: "home", component: () => import("./pages/DashboardPage.vue") },
    { path: "/queue", name: "queue", component: () => import("./pages/QueuePage.vue") },
    // Catalog search is part of the Queue "Add book" flow, not a nav
    // destination of its own.
    { path: "/search", name: "search", component: () => import("./pages/SearchPage.vue") },
    { path: "/book/:id", name: "book", component: () => import("./pages/BookPage.vue") },
    { path: "/sources", name: "sources", component: () => import("./pages/SourcesPage.vue") },
    { path: "/library", name: "library", component: () => import("./pages/LibraryPage.vue") },
    { path: "/bengali", name: "bengali", component: () => import("./pages/BengaliPage.vue") },
    { path: "/lib", redirect: "/library" },
    { path: "/settings", name: "settings", component: () => import("./pages/SettingsPage.vue") },
    // Legacy routes from the pre-revamp 12-item nav. Bookmarks and old
    // links land on the equivalent Settings tab instead of 404ing.
    { path: "/scrapers", redirect: "/settings?tab=acquisition" },
    { path: "/scoring", redirect: "/settings?tab=acquisition" },
    { path: "/mirrors", redirect: "/settings?tab=acquisition" },
    { path: "/schedule", redirect: "/settings?tab=system" },
    { path: "/logs", redirect: "/settings?tab=system" },
    { path: "/setup", redirect: "/settings?tab=system" },
    { path: "/:pathMatch(.*)*", redirect: "/dashboard" },
  ],
})

// Phase 6t.2: apply saved tint hue before mounting so the first paint
// is already in the user's chosen accent.
applyTint(readSavedTint())

const app = createApp(App)
app.use(createPinia())
app.use(router)
if (import.meta.env.PROD) { registerSW({ immediate: true }) }

app.mount("#app")
