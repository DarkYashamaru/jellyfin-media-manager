<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import './ReEncodeView.css'

type ReencodeLibrary = {
  id: string
  name: string
  kind: string
}

const router = useRouter()
const libraries = ref<ReencodeLibrary[]>([])
const errorMessage = ref('')
const isLoading = ref(true)

const openLibrary = async (libraryName: string) => {
  await router.push({
    name: 're-encode-titles',
    params: {
      libraryName,
    },
    query: {
      scope: 'unwatched',
    },
  })
}

onMounted(async () => {
  try {
    const response = await fetch('/api/reencode/libraries')

    if (!response.ok) {
      throw new Error(`Re-encode library request failed with status ${response.status}`)
    }

    libraries.value = (await response.json()) as ReencodeLibrary[]
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load re-encode libraries.'
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <section class="reencode-library-page">
    <header class="reencode-library-hero">
      <p class="reencode-library-eyebrow">Re-Encode</p>
      <h1 class="reencode-library-title">Choose a library</h1>
      <p class="reencode-library-copy">
        Select a library to inspect the largest candidates for re-encoding. The next step lets you
        switch between unwatched-only results and all titles capped at one hundred entries.
      </p>
    </header>

    <section class="reencode-library-panel">
      <div class="reencode-library-section-header">
        <p class="reencode-library-section-label">Libraries</p>
        <h2 class="reencode-library-section-title">Available for re-encode review</h2>
      </div>

      <p v-if="errorMessage" class="reencode-library-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="reencode-library-empty-state">
        Loading libraries from the backend.
      </p>
      <div v-else class="reencode-library-grid">
        <button
          v-for="library in libraries"
          :key="library.id"
          type="button"
          class="reencode-library-button"
          @click="openLibrary(library.name)"
        >
          <p class="reencode-library-kind">{{ library.kind }}</p>
          <h3 class="reencode-library-name">{{ library.name }}</h3>
          <p class="reencode-library-meta">Open top candidates and inspect per-file profile coverage.</p>
        </button>
      </div>
    </section>
  </section>
</template>
