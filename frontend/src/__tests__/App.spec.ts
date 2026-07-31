import { afterEach, describe, expect, it, vi } from 'vitest'

import { mount } from '@vue/test-utils'
import App from '../App.vue'

describe('App', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders the backend health status', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'ok', service: 'backend' }),
    } as Response)

    const wrapper = mount(App)

    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(wrapper.text()).toContain('Local-only management UI')
    expect(wrapper.text()).toContain('Backend reachable')
    expect(wrapper.text()).toContain('ok')
    expect(wrapper.text()).toContain('backend')
  })
})
