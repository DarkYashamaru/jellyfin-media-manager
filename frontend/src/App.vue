<script setup lang="ts">
import { RouterView } from 'vue-router'

import AppSidebar from '@/components/AppSidebar.vue'
import './App.css'
</script>

<template>
  <div class="app-shell">
    <AppSidebar />
    <main class="app-content">
      <RouterView />
    </main>
  </div>
</template>
