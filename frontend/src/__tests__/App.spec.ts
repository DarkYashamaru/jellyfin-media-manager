import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import App from '../App.vue'
import router from '../router'

describe('App', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders the dashboard and library data', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => [
        {
          id: 'library-1',
          name: 'Movies',
          kind: 'movies',
          collection_type: 'movies',
          source_paths: ['/media/movies'],
          missing_source_paths: [],
        },
      ],
    } as Response)

    router.push('/')
    await router.isReady()

    const wrapper = mount(App, {
      global: {
        plugins: [router],
      },
    })

    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(wrapper.text()).toContain('Dashboard')
    expect(wrapper.text()).toContain('Home')
    expect(wrapper.text()).toContain('Analysis')
    expect(wrapper.text()).toContain('Re-Encode')
    expect(wrapper.text()).toContain('Movies')
    expect(wrapper.text()).toContain('1 libraries available')
  })
})
