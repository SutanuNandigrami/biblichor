<!-- Mobile bottom nav: the five primary destinations, evenly spaced.
     Only renders on <768px (md:hidden). Respects iOS home indicator. -->
<script setup lang="ts">
import { RouterLink } from "vue-router"
import { NAV_ITEMS } from "@/lib/nav"
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-30 bg-card border-t border-border md:hidden"
    :style="{ paddingBottom: 'var(--safe-area-bottom)' }"
    aria-label="Primary"
  >
    <ul class="flex px-2 py-1.5 gap-1">
      <li v-for="item in NAV_ITEMS" :key="item.to" class="flex-1">
        <RouterLink
          :to="item.to"
          class="flex flex-col items-center justify-center h-12 rounded-lg
                 text-[10px] font-medium text-muted-foreground
                 hover:text-foreground transition-colors"
          active-class="text-primary-foreground bg-primary"
        >
          <component :is="item.icon" class="w-5 h-5" />
          <span class="leading-tight mt-0.5">{{ item.label }}</span>
        </RouterLink>
      </li>
    </ul>
  </nav>
</template>
