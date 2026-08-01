<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

import './ReEncodeStatusView.css'

type JobFile = {
  input_path: string
  output_path: string
  profile_name: string
  return_code: number
  stdout: string
  stderr: string
}

type ReencodeJob = {
  job_id: string
  title_id: string
  title_name: string
  library_name: string
  profile_name: string
  status: string
  created_at: string
  started_at: string | null
  finished_at: string | null
  total_files: number
  completed_files: number
  current_file: string | null
  current_output_path: string | null
  last_output_line: string | null
  error_message: string | null
  output_root: string
  results: JobFile[]
}

const job = ref<ReencodeJob | null>(null)
const errorMessage = ref('')
const isLoading = ref(true)
let pollHandle: number | null = null

const progressPercent = computed(() => {
  if (job.value === null || job.value.total_files === 0) {
    return 0
  }

  return Math.round((job.value.completed_files / job.value.total_files) * 100)
})

const statusClass = computed(() => {
  if (job.value === null) {
    return ''
  }

  return job.value.status
})

const loadStatus = async () => {
  try {
    const response = await fetch('/api/reencode/jobs/latest')

    if (!response.ok) {
      throw new Error(`Status request failed with status ${response.status}`)
    }

    job.value = (await response.json()) as ReencodeJob | null
    errorMessage.value = ''
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to load the re-encode job status.'
  } finally {
    isLoading.value = false
  }
}

onMounted(async () => {
  await loadStatus()
  pollHandle = window.setInterval(() => {
    void loadStatus()
  }, 3000)
})

onUnmounted(() => {
  if (pollHandle !== null) {
    window.clearInterval(pollHandle)
  }
})
</script>

<template>
  <section class="reencode-status-page">
    <header class="reencode-status-hero">
      <p class="reencode-status-eyebrow">Encode Status</p>
      <h1 class="reencode-status-title">Current background job</h1>
      <p class="reencode-status-copy">
        Re-encode jobs continue on the backend even if you leave the page. This view polls the
        latest known job and shows progress, current file, and recent results.
      </p>
      <p v-if="job" class="reencode-status-summary" :class="statusClass">
        {{ job.status }} | {{ job.title_name }} | {{ job.completed_files }}/{{ job.total_files }} files
      </p>
    </header>

    <section class="reencode-status-panel">
      <div>
        <p class="reencode-status-section-label">Progress</p>
        <h2 class="reencode-status-section-title">Latest job snapshot</h2>
      </div>

      <p v-if="errorMessage" class="reencode-status-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="reencode-status-empty-state">Loading job status.</p>
      <p v-else-if="job === null" class="reencode-status-empty-state">
        No re-encode job has been started yet.
      </p>
      <template v-else>
        <div class="reencode-status-grid">
          <article class="reencode-status-card">
            <p class="reencode-status-item-label">Title</p>
            <p class="reencode-status-card-value">{{ job.title_name }}</p>
          </article>
          <article class="reencode-status-card">
            <p class="reencode-status-item-label">Library</p>
            <p class="reencode-status-card-value">{{ job.library_name }}</p>
          </article>
          <article class="reencode-status-card">
            <p class="reencode-status-item-label">Profile</p>
            <p class="reencode-status-card-value">{{ job.profile_name }}</p>
          </article>
          <article class="reencode-status-card">
            <p class="reencode-status-item-label">Output Root</p>
            <p class="reencode-status-card-value">{{ job.output_root }}</p>
          </article>
        </div>

        <p class="reencode-status-progress">{{ progressPercent }}% complete</p>
        <div class="reencode-status-progress-bar">
          <div class="reencode-status-progress-fill" :style="{ width: `${progressPercent}%` }" />
        </div>

        <p class="reencode-status-item-meta">
          Current file: {{ job.current_file ?? 'No active file' }}
        </p>
        <p class="reencode-status-item-meta">
          Output path: {{ job.current_output_path ?? 'No active output path' }}
        </p>
        <p v-if="job.error_message" class="reencode-status-empty-state error">{{ job.error_message }}</p>
        <p class="reencode-status-item-meta">Created: {{ job.created_at }}</p>
        <p class="reencode-status-item-meta">Started: {{ job.started_at ?? 'Not started yet' }}</p>
        <p class="reencode-status-item-meta">Finished: {{ job.finished_at ?? 'Not finished yet' }}</p>

        <p class="reencode-status-section-label">Last Output</p>
        <pre class="reencode-status-log">{{ job.last_output_line ?? 'No output yet.' }}</pre>
      </template>
    </section>

    <section v-if="job && job.results.length > 0" class="reencode-status-results-panel">
      <div>
        <p class="reencode-status-section-label">Results</p>
        <h2 class="reencode-status-section-title">Completed files</h2>
      </div>
      <div class="reencode-status-results-list">
        <article v-for="result in job.results" :key="result.input_path" class="reencode-status-result">
          <p class="reencode-status-item-label">{{ result.profile_name }}</p>
          <h3 class="reencode-status-item-title">{{ result.input_path }}</h3>
          <p class="reencode-status-item-meta">Output: {{ result.output_path }}</p>
          <p
            class="reencode-status-result-code"
            :class="result.return_code === 0 ? 'ok' : 'error'"
          >
            Return code: {{ result.return_code }}
          </p>
        </article>
      </div>
    </section>
  </section>
</template>
