<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import './ReEncodeTitlesView.css'

import { formatBytes } from '@/utils/format'

type ReencodeTitle = {
  library_id: string
  library_name: string
  library_kind: string
  item_id: string
  name: string
  path: string | null
  size_bytes: number
  is_unwatched: boolean
  inspection_state: string
}

const route = useRoute()
const router = useRouter()
const titles = ref<ReencodeTitle[]>([])
const errorMessage = ref('')
const isLoading = ref(true)

const libraryName = computed(() => String(route.params.libraryName ?? ''))
const scope = computed(() => (route.query.scope === 'all' ? 'all' : 'unwatched'))

const summaryLabel = computed(() => {
  if (isLoading.value) {
    return 'Loading titles'
  }

  if (errorMessage.value) {
    return 'Unable to load titles'
  }

  return `${titles.value.length} titles loaded`
})

const updateScope = async (nextScope: 'unwatched' | 'all') => {
  await router.push({
    name: 're-encode-titles',
    params: {
      libraryName: libraryName.value,
    },
    query: {
      scope: nextScope,
    },
  })
}

const loadTitles = async () => {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await fetch(
      `/api/reencode/libraries/${encodeURIComponent(libraryName.value)}/titles?scope=${scope.value}&limit=100`,
    )

    if (!response.ok) {
      throw new Error(`Re-encode title request failed with status ${response.status}`)
    }

    titles.value = (await response.json()) as ReencodeTitle[]
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load titles for re-encoding.'
  } finally {
    isLoading.value = false
  }
}

onMounted(loadTitles)

watch([libraryName, scope], async () => {
  await loadTitles()
})
</script>

<template>
  <section class="reencode-titles-page">
    <header class="reencode-titles-hero">
      <RouterLink :to="{ name: 're-encode' }" class="reencode-titles-back">
        Back to libraries
      </RouterLink>
      <p class="reencode-titles-eyebrow">Re-Encode</p>
      <h1 class="reencode-titles-title">{{ libraryName }}</h1>
      <p class="reencode-titles-copy">
        Review the largest titles first, then inspect each title to verify that every video file
        has a matching encoding profile.
      </p>
      <p class="reencode-titles-summary">{{ summaryLabel }}</p>

      <div class="reencode-titles-controls">
        <button
          type="button"
          class="reencode-titles-scope-button"
          :class="{ active: scope === 'unwatched' }"
          @click="updateScope('unwatched')"
        >
          Unwatched only
        </button>
        <button
          type="button"
          class="reencode-titles-scope-button"
          :class="{ active: scope === 'all' }"
          @click="updateScope('all')"
        >
          All titles
        </button>
      </div>
    </header>

    <section class="reencode-titles-panel">
      <div class="reencode-titles-section-header">
        <p class="reencode-titles-section-label">Titles</p>
        <h2 class="reencode-titles-section-title">Sorted by disk size</h2>
      </div>

      <p v-if="errorMessage" class="reencode-titles-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="reencode-titles-empty-state">Loading title candidates.</p>
      <p v-else-if="titles.length === 0" class="reencode-titles-empty-state">
        No titles matched this selection.
      </p>
      <div v-else class="reencode-titles-list">
        <article v-for="title in titles" :key="title.item_id" class="reencode-titles-item">
          <div class="reencode-titles-item-header">
            <div>
              <p class="reencode-titles-item-kind">{{ title.library_kind }}</p>
              <h3 class="reencode-titles-item-title">{{ title.name }}</h3>
            </div>
            <p class="reencode-titles-item-size">{{ formatBytes(title.size_bytes) }}</p>
          </div>
          <p class="reencode-titles-item-state">{{ title.inspection_state.replace('_', ' ') }}</p>
          <p class="reencode-titles-item-meta">
            {{ title.is_unwatched ? 'Unwatched title' : 'All-title listing' }}
          </p>
          <p v-if="title.path" class="reencode-titles-item-meta">{{ title.path }}</p>
          <div class="reencode-titles-item-actions">
            <RouterLink
              :to="{ name: 're-encode-inspection', params: { titleId: title.item_id } }"
              class="reencode-titles-link"
            >
              Inspect files
            </RouterLink>
          </div>
        </article>
      </div>
    </section>
  </section>
</template>
