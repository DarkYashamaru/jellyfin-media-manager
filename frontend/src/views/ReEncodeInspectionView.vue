<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import './ReEncodeInspectionView.css'

type ReencodeStream = {
  index: number
  stream_type: string
  codec: string
  language: string | null
  description: string
  width: number | null
  height: number | null
  channels: number | null
  sample_rate_hz: number | null
  is_attached_picture: boolean
}

type ReencodeProbe = {
  input_path: string
  container: string | null
  duration_text: string | null
  bitrate_text: string | null
  streams: ReencodeStream[]
}

type ReencodeVideoFile = {
  input_path: string
  relative_path: string
  stream_layout_signature: string
  stream_layout_label: string
  probe: ReencodeProbe
}

type ReencodeLayoutGroup = {
  signature: string
  label: string
  file_count: number
  sample_relative_paths: string[]
}

type ReencodeProfileOption = {
  name: string
  description: string
  scale_height: number
  video_crf: number
  audio_codec: string
  audio_bitrate: string
  copy_subtitles: boolean
}

type ReencodeInspection = {
  title: {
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
  available_profiles: ReencodeProfileOption[]
  layout_groups: ReencodeLayoutGroup[]
  video_files: ReencodeVideoFile[]
}

const route = useRoute()
const router = useRouter()
const inspection = ref<ReencodeInspection | null>(null)
const outputRoot = ref('')
const selectedProfileName = ref('')
const errorMessage = ref('')
const isLoading = ref(true)

const titleId = computed(() => String(route.params.titleId ?? ''))

const selectedProfile = computed(() => {
  if (inspection.value === null) {
    return null
  }

  return (
    inspection.value.available_profiles.find((profile) => profile.name === selectedProfileName.value) ??
    null
  )
})

const openPlan = async () => {
  window.localStorage.setItem('reencode-output-root', outputRoot.value)
  window.localStorage.setItem('reencode-profile-name', selectedProfileName.value)
  await router.push({
    name: 're-encode-plan',
    params: {
      titleId: titleId.value,
    },
    query: {
      outputRoot: outputRoot.value,
      profileName: selectedProfileName.value,
    },
  })
}

const loadInspection = async () => {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await fetch(`/api/reencode/titles/${encodeURIComponent(titleId.value)}/inspection`)

    if (!response.ok) {
      throw new Error(`Inspection request failed with status ${response.status}`)
    }

    inspection.value = (await response.json()) as ReencodeInspection
    const firstProfile = inspection.value.available_profiles[0]
    if (!selectedProfileName.value && firstProfile !== undefined) {
      selectedProfileName.value = firstProfile.name
    }
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to inspect the selected title.'
  } finally {
    isLoading.value = false
  }
}

onMounted(async () => {
  outputRoot.value = window.localStorage.getItem('reencode-output-root') ?? ''
  selectedProfileName.value = window.localStorage.getItem('reencode-profile-name') ?? ''
  await loadInspection()
})
</script>

<template>
  <section class="reencode-inspection-page">
    <header class="reencode-inspection-hero" v-if="inspection">
      <RouterLink
        :to="{
          name: 're-encode-titles',
          params: { libraryName: inspection.title.library_name },
          query: { scope: inspection.title.is_unwatched ? 'unwatched' : 'all' },
        }"
        class="reencode-inspection-back"
      >
        Back to titles
      </RouterLink>
      <p class="reencode-inspection-eyebrow">Inspection</p>
      <h1 class="reencode-inspection-title">{{ inspection.title.name }}</h1>
      <p class="reencode-inspection-copy">
        Review the files in this title, then choose one of the predefined profiles for the whole
        show or movie.
      </p>
    </header>

    <section v-if="inspection" class="reencode-inspection-form-panel">
      <div>
        <p class="reencode-inspection-section-label">Output Root</p>
        <h2 class="reencode-inspection-section-title">Where encoded files should be written</h2>
        <p class="reencode-inspection-form-note">
          The backend will build paths like
          <code>{output root}/{{ inspection.title.library_name }}/{{ inspection.title.name }}/Season #/video</code>
          by preserving the title-relative folder structure.
        </p>
      </div>

      <div class="reencode-inspection-form-grid">
        <div class="reencode-inspection-form-row">
          <label class="reencode-inspection-input-label" for="output-root">Output root folder</label>
          <input
            id="output-root"
            v-model="outputRoot"
            type="text"
            class="reencode-inspection-input"
            placeholder="/home/user/Videos/transcoded"
          />
        </div>

        <div class="reencode-inspection-form-row">
          <label class="reencode-inspection-input-label" for="profile-name">Encoding profile</label>
          <select id="profile-name" v-model="selectedProfileName" class="reencode-inspection-input">
            <option
              v-for="profile in inspection.available_profiles"
              :key="profile.name"
              :value="profile.name"
            >
              {{ profile.name }}
            </option>
          </select>
        </div>
      </div>

      <div v-if="selectedProfile" class="reencode-inspection-profile-summary">
        <p class="reencode-inspection-file-meta">{{ selectedProfile.description }}</p>
        <p class="reencode-inspection-file-meta">
          Output: {{ selectedProfile.scale_height }}p | CRF: {{ selectedProfile.video_crf }}
        </p>
        <p class="reencode-inspection-file-meta">
          Audio target: {{ selectedProfile.audio_codec }} {{ selectedProfile.audio_bitrate }}
        </p>
        <p class="reencode-inspection-file-meta">
          Subtitles: {{ selectedProfile.copy_subtitles ? 'copy' : 'drop' }}
        </p>
      </div>

      <div class="reencode-inspection-actions">
        <button
          type="button"
          class="reencode-inspection-button"
          :disabled="selectedProfileName.trim().length === 0 || outputRoot.trim().length === 0"
          @click="openPlan"
        >
          Preview plan
        </button>
      </div>
    </section>

    <section class="reencode-inspection-panel">
      <div>
        <p class="reencode-inspection-section-label">Stream Layouts</p>
        <h2 class="reencode-inspection-section-title">What is inside this title</h2>
      </div>

      <p v-if="errorMessage" class="reencode-inspection-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="reencode-inspection-empty-state">Inspecting video files.</p>
      <p
        v-else-if="inspection !== null && inspection.layout_groups.length === 0"
        class="reencode-inspection-empty-state"
      >
        No video files were found for this title.
      </p>
      <div v-else-if="inspection" class="reencode-inspection-grid">
        <article
          v-for="group in inspection.layout_groups"
          :key="group.signature"
          class="reencode-inspection-file"
        >
          <div class="reencode-inspection-file-header">
            <div>
              <p class="reencode-inspection-file-kind">layout group</p>
              <h3 class="reencode-inspection-file-title">{{ group.label }}</h3>
            </div>
          </div>

          <p class="reencode-inspection-file-meta">Files in group: {{ group.file_count }}</p>
          <p class="reencode-inspection-file-meta">
            Sample files: {{ group.sample_relative_paths.join(' | ') }}
          </p>
          <p class="reencode-inspection-file-path">{{ group.signature }}</p>

          <div class="reencode-inspection-group-files">
            <p
              v-for="videoFile in inspection.video_files.filter(
                (candidate) => candidate.stream_layout_signature === group.signature,
              )"
              :key="videoFile.input_path"
              class="reencode-inspection-file-meta"
            >
              {{ videoFile.relative_path }}
            </p>
          </div>
        </article>
      </div>
    </section>
  </section>
</template>
