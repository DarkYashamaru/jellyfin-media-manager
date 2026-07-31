<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

type HealthResponse = {
  status: string
  service: string
}

const health = ref<HealthResponse | null>(null)
const errorMessage = ref('')
const isLoading = ref(true)

const statusLabel = computed(() => {
  if (isLoading.value) {
    return 'Checking backend'
  }

  if (errorMessage.value) {
    return 'Backend unavailable'
  }

  return 'Backend reachable'
})

onMounted(async () => {
  try {
    const response = await fetch('/api/health')

    if (!response.ok) {
      throw new Error(`Health check failed with status ${response.status}`)
    }

    health.value = (await response.json()) as HealthResponse
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : 'Unable to contact the backend.'
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <main class="shell">
    <section class="panel">
      <p class="eyebrow">Jellyfin Media Manager</p>
      <h1>Local-only management UI</h1>
      <p class="lede">
        This frontend stays on your machine and talks only to the backend running on
        <code>127.0.0.1:6601</code>.
      </p>

      <div class="status-card" :data-state="errorMessage ? 'error' : health ? 'ready' : 'loading'">
        <p class="status-label">{{ statusLabel }}</p>
        <p v-if="health" class="status-value">
          <strong>{{ health.status }}</strong>
          <span>{{ health.service }}</span>
        </p>
        <p v-else-if="errorMessage" class="status-error">{{ errorMessage }}</p>
        <p v-else class="status-hint">Waiting for the health check response.</p>
      </div>
    </section>
  </main>
</template>

<style scoped>
:global(body) {
  margin: 0;
  font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
  background:
    radial-gradient(circle at top, rgba(216, 122, 61, 0.22), transparent 32%),
    linear-gradient(135deg, #191919 0%, #0d0d0d 55%, #15110f 100%);
  color: #f4efe8;
}

:global(*) {
  box-sizing: border-box;
}

.shell {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
}

.panel {
  width: min(720px, 100%);
  padding: 32px;
  border: 1px solid rgba(244, 239, 232, 0.12);
  border-radius: 24px;
  background: rgba(19, 19, 19, 0.82);
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(18px);
}

.eyebrow {
  margin: 0 0 12px;
  color: #f7a86b;
  text-transform: uppercase;
  letter-spacing: 0.18em;
  font-size: 0.8rem;
}

h1 {
  margin: 0;
  font-size: clamp(2.4rem, 6vw, 4.4rem);
  line-height: 0.95;
}

.lede {
  margin: 20px 0 0;
  max-width: 44ch;
  color: rgba(244, 239, 232, 0.78);
  font-size: 1.05rem;
  line-height: 1.6;
}

code {
  font-family: "IBM Plex Mono", "Fira Code", monospace;
  color: #ffd3b3;
}

.status-card {
  margin-top: 28px;
  padding: 20px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.status-card[data-state='ready'] {
  border-color: rgba(120, 219, 165, 0.35);
}

.status-card[data-state='error'] {
  border-color: rgba(240, 92, 92, 0.35);
}

.status-label,
.status-value,
.status-error,
.status-hint {
  margin: 0;
}

.status-label {
  font-size: 0.9rem;
  text-transform: uppercase;
  letter-spacing: 0.12em;
  color: rgba(244, 239, 232, 0.6);
}

.status-value {
  display: flex;
  gap: 12px;
  align-items: baseline;
  margin-top: 10px;
  font-size: 1.35rem;
}

.status-value strong {
  color: #78dba5;
}

.status-value span {
  color: rgba(244, 239, 232, 0.78);
  text-transform: capitalize;
}

.status-error {
  margin-top: 10px;
  color: #ff8a8a;
}

.status-hint {
  margin-top: 10px;
  color: rgba(244, 239, 232, 0.72);
}

@media (max-width: 640px) {
  .panel {
    padding: 24px;
  }

  .status-value {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
