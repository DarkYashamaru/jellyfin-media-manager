<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import './HomeView.css'

type Library = {
  id: string
  name: string
  kind: string
  collection_type: string | null
  source_paths: string[]
  missing_source_paths: string[]
}

const libraries = ref<Library[]>([])
const errorMessage = ref('')
const isLoading = ref(true)

const libraryCountLabel = computed(() => {
  if (isLoading.value) {
    return 'Loading libraries'
  }

  if (errorMessage.value) {
    return 'Library scan unavailable'
  }

  return `${libraries.value.length} libraries available`
})

onMounted(async () => {
  try {
    const response = await fetch('/api/libraries')

    if (!response.ok) {
      throw new Error(`Library request failed with status ${response.status}`)
    }

    libraries.value = (await response.json()) as Library[]
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load Jellyfin libraries.'
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <section class="page">
    <header class="hero">
      <div>
        <p class="eyebrow">Home</p>
        <h1>Dashboard</h1>
        <p class="lede">
          Inspect your Jellyfin libraries and jump into cleanup workflows without exposing the
          management UI beyond this machine.
        </p>
      </div>
      <div class="hero-note">
        <p class="hero-note-label">Status</p>
        <p class="hero-note-value">{{ libraryCountLabel }}</p>
      </div>
    </header>

    <section class="content-grid">
      <article class="panel">
        <div class="panel-header">
          <div>
            <p class="section-label">Libraries</p>
            <h2>Available in Jellyfin</h2>
          </div>
        </div>

        <p v-if="errorMessage" class="empty-state error">{{ errorMessage }}</p>
        <p v-else-if="isLoading" class="empty-state">Fetching libraries from the backend.</p>
        <div v-else class="library-grid">
          <article v-for="library in libraries" :key="library.id" class="library-card">
            <p class="library-kind">{{ library.kind }}</p>
            <h3>{{ library.name }}</h3>
            <p class="library-meta">
              Collection: {{ library.collection_type ?? 'unknown' }}
            </p>
            <p class="library-meta">
              Sources: {{ library.source_paths.length }}
            </p>
            <p v-if="library.missing_source_paths.length > 0" class="library-warning">
              Missing sources: {{ library.missing_source_paths.length }}
            </p>
          </article>
        </div>
      </article>

      <article class="panel">
        <div class="panel-header">
          <div>
            <p class="section-label">Workflows</p>
            <h2>Session shortcuts</h2>
          </div>
        </div>

        <div class="action-list">
          <button type="button" class="action-card" disabled>
            <span>Analysis session</span>
            <small>Placeholder for title review and cleanup decisions.</small>
          </button>
          <button type="button" class="action-card" disabled>
            <span>Re-encode session</span>
            <small>Placeholder for transcoding queues and execution controls.</small>
          </button>
        </div>
      </article>

      <article class="panel info-panel">
        <div class="panel-header">
          <div>
            <p class="section-label">General Information</p>
            <h2>Runtime assumptions</h2>
          </div>
        </div>

        <ul class="info-list">
          <li>Frontend development server stays on <code>127.0.0.1</code>.</li>
          <li>Backend API is expected on <code>127.0.0.1:6601</code>.</li>
          <li>Paths and server details continue to come from local environment variables.</li>
        </ul>
      </article>
    </section>
  </section>
</template>
