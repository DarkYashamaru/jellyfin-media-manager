<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import './AnalysisView.css'

type AnalysisLibrary = {
  id: string
  name: string
  kind: string
}

const router = useRouter()
const libraries = ref<AnalysisLibrary[]>([])
const errorMessage = ref('')
const isLoading = ref(true)

const openLibraryResults = async (libraryName: string) => {
  await router.push({
    name: 'analysis-results',
    params: {
      libraryName,
    },
  })
}

onMounted(async () => {
  try {
    const response = await fetch('/api/analysis/libraries')

    if (!response.ok) {
      throw new Error(`Analysis library request failed with status ${response.status}`)
    }

    libraries.value = (await response.json()) as AnalysisLibrary[]
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load analysis libraries.'
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <section class="analysis-page">
    <header class="analysis-hero">
      <p class="analysis-eyebrow">Analysis</p>
      <h1 class="analysis-title">Choose a library</h1>
      <p class="analysis-hero-copy">
        Start by selecting a Jellyfin library. The next view will show unwatched titles sorted by
        disk usage so larger cleanup candidates rise to the top.
      </p>
    </header>

    <section class="analysis-panel">
      <div class="analysis-section-header">
        <p class="analysis-section-label">Libraries</p>
        <h2 class="analysis-section-title">Available for cleanup analysis</h2>
      </div>

      <p v-if="errorMessage" class="analysis-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="analysis-empty-state">Loading libraries from the backend.</p>
      <div v-else class="analysis-library-grid">
        <button
          v-for="library in libraries"
          :key="library.id"
          type="button"
          class="analysis-library-button"
          @click="openLibraryResults(library.name)"
        >
          <p class="analysis-library-kind">{{ library.kind }}</p>
          <h3 class="analysis-library-name">{{ library.name }}</h3>
          <p class="analysis-library-meta">Open unwatched titles for this library.</p>
        </button>
      </div>
    </section>
  </section>
</template>
