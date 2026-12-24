import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  update: vi.fn(),
  harnessesList: vi.fn(),
  settingsGet: vi.fn(),
  repositoriesList: vi.fn(),
  push: vi.fn()
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))

vi.mock('../api', () => ({
  api: {
    projects: {
      get: mocks.get,
      update: mocks.update
    },
    harnesses: { list: mocks.harnessesList },
    settings: { get: mocks.settingsGet },
    repositories: { list: mocks.repositoriesList }
  }
}))

import ProjectView from '../views/ProjectView.vue'
import { defaultTaskStatuses } from '../statuses'
import { store } from '../store'

const RouterLinkStub = {
  props: ['to'],
  template: '<a :href="typeof to === \'string\' ? to : to.path"><slot /></a>'
}

const stub = { global: { stubs: { RouterLink: RouterLinkStub } } }

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.harnesses = [{ id: 'h1', name: 'OpenCode' }]
  store.repositories = [
    { id: 'r1', name: 'acme/api' },
    { id: 'r2', name: 'acme/web' }
  ]
  store.statuses = defaultTaskStatuses()
  mocks.harnessesList.mockImplementation(async () => store.harnesses)
  mocks.settingsGet.mockResolvedValue({ effective: {} })
  mocks.repositoriesList.mockImplementation(async () => store.repositories)
  mocks.update.mockResolvedValue({})
  vi.spyOn(store, 'loadProjects').mockResolvedValue()
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('ProjectView', () => {
  it('loads a project, saves its settings, and returns to the list', async () => {
    mocks.get.mockResolvedValue({
      id: 'p1',
      name: 'Atlas',
      description: 'map',
      harness_id: 'h1',
      model: 'zai/glm',
      repository_ids: ['r1', 'r2'],
      task_statuses: [
        { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
        { value: 'done', label: 'Done', emoji: '✅', closed: true },
        { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
      ]
    })
    const wrapper = mount(ProjectView, { props: { id: 'p1' }, ...stub })
    await flushPromises()
    expect(mocks.get).toHaveBeenCalledWith('p1')
    expect(wrapper.text()).toContain('Edit project')

    const inputs = wrapper.findAll('input.input')
    await inputs[0].setValue('Atlas v2')
    await inputs[1].setValue('updated map')
    await wrapper.get('.btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith('p1', {
      name: 'Atlas v2',
      description: 'updated map',
      harness_id: 'h1',
      model: 'zai/glm',
      repository_ids: ['r1', 'r2'],
      task_statuses: [
        { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
        { value: 'done', label: 'Done', emoji: '✅', closed: true },
        { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
      ]
    })
    expect(mocks.push).toHaveBeenCalledWith('/projects')
  })

  it('seeds missing statuses from the app statuses and saves edits to them', async () => {
    store.statuses = [
      { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
      { value: 'done', label: 'Done', emoji: '✅', closed: true },
      { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
    ]
    mocks.settingsGet.mockResolvedValue({
      effective: { task_statuses: JSON.stringify(store.statuses) }
    })
    mocks.get.mockResolvedValue({
      id: 'p1',
      name: 'Atlas',
      description: '',
      repository_ids: []
    })
    const wrapper = mount(ProjectView, { props: { id: 'p1' }, ...stub })
    await flushPromises()
    const rows = wrapper.findAll('.status-row')
    expect(rows.map((row) => row.findAll('input')[1].element.value)).toEqual(['Ready', 'Done', 'Archived'])

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Add status')
      .trigger('click')
    const added = wrapper.findAll('.status-row').at(-1)
    await added.findAll('input')[1].setValue('Shipped')
    await wrapper.get('.btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      'p1',
      expect.objectContaining({
        task_statuses: [
          expect.objectContaining({ value: 'ready' }),
          expect.objectContaining({ value: 'done' }),
          expect.objectContaining({ value: 'archived' }),
          expect.objectContaining({ value: 'shipped', label: 'Shipped' })
        ]
      })
    )
  })

  it('edits a project with one or many repositories', async () => {
    mocks.get.mockResolvedValue({
      id: 'p1',
      name: 'Beacon',
      description: '',
      repository_ids: ['r1', 'r2'],
      task_statuses: defaultTaskStatuses()
    })
    const wrapper = mount(ProjectView, { props: { id: 'p1' }, ...stub })
    await flushPromises()
    expect(wrapper.text()).toContain('acme/api')
    expect(wrapper.text()).toContain('acme/web')

    await wrapper.findAll('.project-repositories-edit .chip').at(0).find('.chip-x').trigger('click')
    await flushPromises()
    await wrapper.get('.btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith('p1', expect.objectContaining({ repository_ids: ['r2'] }))
  })

  it('shows a not-found message when the project is missing', async () => {
    mocks.get.mockRejectedValue(new Error('not found'))
    const wrapper = mount(ProjectView, { props: { id: 'missing' }, ...stub })
    await flushPromises()
    expect(wrapper.text()).toContain('Project not found.')
  })
})
