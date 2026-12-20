import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  authStatus: vi.fn(),
  authLogout: vi.fn()
}))

const route = reactive({ fullPath: '/task/t1?tab=1', name: 'task', params: { id: 't1' }, query: {} })

vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: mocks.push })
}))

vi.mock('../api', () => ({
  api: {
    auth: {
      status: mocks.authStatus,
      logout: mocks.authLogout,
      loginUrl: (next = '/') => `/api/auth/login?next=${encodeURIComponent(next)}`
    },
    tasks: { update: vi.fn(), create: vi.fn() },
    github: { issues: vi.fn(), issue: vi.fn() }
  }
}))

import App from '../App.vue'
import { store } from '../store'

const RouterLinkStub = { props: ['to'], template: '<a><slot /></a>' }
const SearchSelectStub = { props: ['modelValue', 'options'], template: '<div class="ss"></div>' }
const passthrough = { template: '<div><slot /></div>' }
const stubs = {
  RouterLink: RouterLinkStub,
  RouterView: true,
  SearchSelect: SearchSelectStub,
  RepositorySelect: passthrough,
  StatusIcon: true,
  PriorityIcon: true,
  CommandPalette: passthrough
}

function mountApp() {
  return mount(App, { attachTo: document.body, global: { stubs } })
}

beforeEach(() => {
  vi.clearAllMocks()
  route.fullPath = '/task/t1?tab=1'
  route.name = 'task'
  route.params = { id: 't1' }
  route.query = {}
  store.tasks = []
  store.tags = []
  store.people = []
  store.items = []
  store.repositories = []
  store.groups = []
  store.harnesses = []
  store.settings = {}
  store.toast = null
  store.hintMode = false
  vi.spyOn(store, 'loadTasks').mockResolvedValue()
  vi.spyOn(store, 'loadTags').mockResolvedValue()
  vi.spyOn(store, 'loadInbox').mockResolvedValue()
  vi.spyOn(store, 'loadGroups').mockResolvedValue()
  vi.spyOn(store, 'loadRepositories').mockResolvedValue()
  vi.spyOn(store, 'loadPeople').mockResolvedValue()
  vi.spyOn(store, 'loadItems').mockResolvedValue()
  vi.spyOn(store, 'loadHarnesses').mockResolvedValue()
  vi.spyOn(store, 'loadSettings').mockResolvedValue()
  mocks.authLogout.mockResolvedValue(null)
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('authentication UI', () => {
  it('shows the sign-in screen and skips data loads when signed out', async () => {
    mocks.authStatus.mockResolvedValue({
      auth_enabled: true,
      configured: true,
      authenticated: false,
      user: null,
      missing: []
    })
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('.auth-page').exists()).toBe(true)
    const link = wrapper.find('.auth-google')
    expect(link.attributes('href')).toBe(`/api/auth/login?next=${encodeURIComponent('/task/t1?tab=1')}`)
    expect(store.loadTasks).not.toHaveBeenCalled()
    expect(wrapper.find('.app').exists()).toBe(false)
  })

  it('shows the callback error from the query and strips it from the next path', async () => {
    route.query = { auth_error: 'not_allowed' }
    mocks.authStatus.mockResolvedValue({
      auth_enabled: true,
      configured: true,
      authenticated: false,
      user: null,
      missing: []
    })
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('.auth-error').text()).toContain('not allowed')
    expect(wrapper.find('.auth-google').attributes('href')).toBe(
      `/api/auth/login?next=${encodeURIComponent('/task/t1?tab=1')}`
    )
  })

  it('lists missing configuration when auth is enabled but not configured', async () => {
    mocks.authStatus.mockResolvedValue({
      auth_enabled: true,
      configured: false,
      authenticated: false,
      user: null,
      missing: ['AGENTIC_GOOGLE_CLIENT_ID', 'AGENTIC_AUTH_ALLOWED_EMAILS']
    })
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('.auth-config').text()).toContain('AGENTIC_GOOGLE_CLIENT_ID')
    expect(wrapper.find('.auth-config').text()).toContain('AGENTIC_AUTH_ALLOWED_EMAILS')
    expect(wrapper.find('.auth-google').exists()).toBe(false)
  })

  it('loads the app when signed in, shows the account, and signs out', async () => {
    mocks.authStatus.mockResolvedValue({
      auth_enabled: true,
      configured: true,
      authenticated: true,
      user: { email: 'owner@example.com', name: 'Owner', picture_url: '' },
      missing: []
    })
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('.app').exists()).toBe(true)
    expect(store.loadTasks).toHaveBeenCalled()
    expect(wrapper.find('.sidebar-account-name').text()).toBe('Owner')

    await wrapper.find('.sidebar-signout').trigger('click')
    await flushPromises()
    expect(mocks.authLogout).toHaveBeenCalled()
    expect(wrapper.find('.auth-page').exists()).toBe(true)
  })

  it('returns to sign-in when an API request reports an expired session', async () => {
    mocks.authStatus.mockResolvedValue({
      auth_enabled: true,
      configured: true,
      authenticated: true,
      user: { email: 'owner@example.com', name: 'Owner', picture_url: '' },
      missing: []
    })
    const wrapper = mountApp()
    await flushPromises()
    expect(wrapper.find('.app').exists()).toBe(true)

    window.dispatchEvent(new CustomEvent('agentic:unauthorized'))
    await flushPromises()
    expect(wrapper.find('.auth-page').exists()).toBe(true)
  })

  it('renders the app when auth is disabled by the server', async () => {
    mocks.authStatus.mockResolvedValue({
      auth_enabled: false,
      configured: false,
      authenticated: true,
      user: null,
      missing: []
    })
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('.app').exists()).toBe(true)
    expect(wrapper.find('.sidebar-account').exists()).toBe(false)
    expect(store.loadTasks).toHaveBeenCalled()
  })
})
