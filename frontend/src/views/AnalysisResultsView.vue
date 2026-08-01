<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import './AnalysisResultsView.css'

type UnwatchedTitle = {
  library_name: string
  library_kind: string
  title_name: string
  title_path: string | null
  size_bytes: number
}

const route = useRoute()
const titles = ref<UnwatchedTitle[]>([])
const errorMessage = ref('')
const isLoading = ref(true)

const libraryName = computed(() => String(route.params.libraryName ?? ''))

const titleCountLabel = computed(() => {
  if (isLoading.value) {
    return 'Loading unwatched titles'
  }

  if (errorMessage.value) {
    return 'Unable to load results'
  }

  return `${titles.value.length} unwatched titles`
})

const formatSize = (sizeBytes: number) => {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let size = sizeBytes
  let unitIndex = 0

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex += 1
  }

  return `${size.toFixed(2)} ${units[unitIndex]}`
}

onMounted(async () => {
  try {
    const response = await fetch(
      `/api/analysis/libraries/${encodeURIComponent(libraryName.value)}/unwatched`,
    )

    if (!response.ok) {
      throw new Error(`Unwatched title request failed with status ${response.status}`)
    }

    titles.value = (await response.json()) as UnwatchedTitle[]
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load unwatched titles.'
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <section class="analysis-results-page">
    <header class="analysis-results-hero">
      <RouterLink :to="{ name: 'analysis' }" class="analysis-results-back">
        Back to libraries
      </RouterLink>
      <p class="analysis-results-eyebrow">Analysis Results</p>
      <h1 class="analysis-results-title">{{ libraryName }}</h1>
      <p class="analysis-results-copy">
        Unwatched titles are sorted by disk usage so the largest candidates are visible first.
      </p>
      <p class="analysis-results-summary">{{ titleCountLabel }}</p>
    </header>

    <section class="analysis-results-panel">
      <div class="analysis-results-section-header">
        <p class="analysis-results-section-label">Unwatched Titles</p>
        <h2 class="analysis-results-section-title">Largest items first</h2>
      </div>

      <p v-if="errorMessage" class="analysis-results-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="analysis-results-empty-state">
        Loading unwatched titles from the backend.
      </p>
      <p v-else-if="titles.length === 0" class="analysis-results-empty-state">
        No unwatched titles were found for this library.
      </p>
      <div v-else class="analysis-results-list">
        <article
          v-for="(title, index) in titles"
          :key="`${title.library_name}-${title.title_name}-${index}`"
          class="analysis-results-item"
        >
          <div class="analysis-results-item-header">
            <div>
              <p class="analysis-results-item-rank">#{{ index + 1 }}</p>
              <h3 class="analysis-results-item-title">{{ title.title_name }}</h3>
            </div>
            <p class="analysis-results-item-size">{{ formatSize(title.size_bytes) }}</p>
          </div>
          <p class="analysis-results-item-meta">Type: {{ title.library_kind }}</p>
          <p v-if="title.title_path" class="analysis-results-item-path">{{ title.title_path }}</p>
        </article>
      </div>
    </section>
  </section>
</template>
