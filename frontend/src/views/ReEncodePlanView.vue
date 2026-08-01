<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import './ReEncodePlanView.css'

type PlanFile = {
  input_path: string
  output_path: string
  profile_name: string
  selected_video_codec: string
  uses_hardware_encoder: boolean
  video_action: string
  audio_action: string
  subtitle_action: string
  ffmpeg_args: string[]
}

type PlanPreview = {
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
  output_root: string
  profile_name: string
  plans: PlanFile[]
}

const route = useRoute()
const router = useRouter()
const preview = ref<PlanPreview | null>(null)
const outputRoot = ref('')
const errorMessage = ref('')
const isLoading = ref(true)
const isRunningJob = ref(false)

const titleId = computed(() => String(route.params.titleId ?? ''))
const profileName = ref('')

const loadPreview = async () => {
  isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await fetch(`/api/reencode/titles/${encodeURIComponent(titleId.value)}/plan`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        output_root: outputRoot.value,
        profile_name: profileName.value,
      }),
    })

    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as { detail?: string } | null
      throw new Error(payload?.detail ?? `Plan request failed with status ${response.status}`)
    }

    preview.value = (await response.json()) as PlanPreview
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : 'Unable to load the re-encode plan.'
  } finally {
    isLoading.value = false
  }
}

const startJob = async () => {
  if (outputRoot.value.trim().length === 0 || profileName.value.trim().length === 0) {
    return
  }

  isRunningJob.value = true
  errorMessage.value = ''

  try {
    const response = await fetch(`/api/reencode/titles/${encodeURIComponent(titleId.value)}/jobs`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        output_root: outputRoot.value,
        profile_name: profileName.value,
      }),
    })

    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as { detail?: string } | null
      throw new Error(payload?.detail ?? `Job request failed with status ${response.status}`)
    }

    await response.json()
    await router.push({ name: 're-encode-status' })
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to start the re-encode job.'
  } finally {
    isRunningJob.value = false
  }
}

onMounted(async () => {
  outputRoot.value =
    String(route.query.outputRoot ?? '') || window.localStorage.getItem('reencode-output-root') || ''
  profileName.value =
    String(route.query.profileName ?? '') || window.localStorage.getItem('reencode-profile-name') || ''

  if (outputRoot.value.trim().length > 0 && profileName.value.trim().length > 0) {
    await loadPreview()
  } else {
    isLoading.value = false
    errorMessage.value = 'Choose an output root and a profile on the inspection page or enter them here.'
  }
})
</script>

<template>
  <section class="reencode-plan-page">
    <header class="reencode-plan-hero">
      <RouterLink
        :to="{ name: 're-encode-inspection', params: { titleId } }"
        class="reencode-plan-back"
      >
        Back to inspection
      </RouterLink>
      <p class="reencode-plan-eyebrow">Plan Review</p>
      <h1 class="reencode-plan-title">{{ preview?.title.name ?? 'Re-encode plan' }}</h1>
      <p class="reencode-plan-copy">
        Review the exact output paths and stream actions before starting the encoding run.
      </p>
      <p v-if="preview" class="reencode-plan-summary">
        {{ preview.plans.length }} files in this plan using {{ preview.profile_name }}.
      </p>

      <div class="reencode-plan-form-row">
        <label class="reencode-plan-input-label" for="plan-output-root">Output root folder</label>
        <input
          id="plan-output-root"
          v-model="outputRoot"
          type="text"
          class="reencode-plan-input"
          placeholder="/home/user/Videos/transcoded"
        />
      </div>

      <div class="reencode-plan-form-row">
        <label class="reencode-plan-input-label" for="plan-profile-name">Profile name</label>
        <input
          id="plan-profile-name"
          v-model="profileName"
          type="text"
          class="reencode-plan-input"
          placeholder="av1_720p_standard"
        />
      </div>

      <div class="reencode-plan-actions">
        <button
          type="button"
          class="reencode-plan-button"
          :disabled="outputRoot.trim().length === 0 || profileName.trim().length === 0 || isLoading"
          @click="loadPreview"
        >
          Refresh plan
        </button>
        <button
          type="button"
          class="reencode-plan-button"
          :disabled="preview === null || isRunningJob"
          @click="startJob"
        >
          Start encoding
        </button>
      </div>
    </header>

    <section class="reencode-plan-panel">
      <div>
        <p class="reencode-plan-section-label">Plan</p>
        <h2 class="reencode-plan-section-title">Per-file output preview</h2>
      </div>

      <p v-if="errorMessage" class="reencode-plan-empty-state error">{{ errorMessage }}</p>
      <p v-else-if="isLoading" class="reencode-plan-empty-state">Building the re-encode plan.</p>
      <div v-else-if="preview" class="reencode-plan-list">
        <article v-for="plan in preview.plans" :key="plan.input_path" class="reencode-plan-item">
          <p class="reencode-plan-item-label">{{ plan.profile_name }}</p>
          <h3 class="reencode-plan-item-title">{{ plan.input_path }}</h3>
          <p class="reencode-plan-item-meta">Output: {{ plan.output_path }}</p>
          <p class="reencode-plan-item-meta">
            Encoder: {{ plan.selected_video_codec }}
            {{ plan.uses_hardware_encoder ? '(hardware)' : '(software)' }}
          </p>
          <p class="reencode-plan-item-meta">Video: {{ plan.video_action }}</p>
          <p class="reencode-plan-item-meta">Audio: {{ plan.audio_action }}</p>
          <p class="reencode-plan-item-meta">Subtitles: {{ plan.subtitle_action }}</p>
          <p class="reencode-plan-code">{{ plan.ffmpeg_args.join(' ') }}</p>
        </article>
      </div>
    </section>

  </section>
</template>
