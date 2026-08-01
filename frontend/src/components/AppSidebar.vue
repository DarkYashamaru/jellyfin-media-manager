<script setup lang="ts">
import { RouterLink } from 'vue-router'

import './AppSidebar.css'

const navigationItems = [
  { name: 'Home', to: '/' },
  { name: 'Analysis', to: '/analysis' },
  { name: 'Re-Encode', to: '/re-encode' },
  { name: 'Encode Status', to: '/re-encode/status' },
]
</script>

<template>
  <aside class="sidebar">
    <div class="brand">
      <p class="brand-mark">JMM</p>
      <div>
        <p class="brand-name">Jellyfin Media Manager</p>
        <p class="brand-meta">Local admin surface</p>
      </div>
    </div>

    <nav class="nav">
      <RouterLink
        v-for="item in navigationItems"
        :key="item.to"
        :to="item.to"
        class="nav-link"
      >
        {{ item.name }}
      </RouterLink>
    </nav>
  </aside>
</template>
