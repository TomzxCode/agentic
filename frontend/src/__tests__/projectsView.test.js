import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
  repositoriesList: vi.fn(),
  push: vi.fn()
}))

vi.mock('../api', () => ({
  api: {
    projects: {
      list: mocks.list,
      create: mocks.create,
      update: mocks.update,
      remove: mocks.remove
    },
    repositories: {
      list: mocks.repositoriesList
    }
  }
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))

import ProjectsView from '../views/ProjectsView.vue'
import RepositorySelect from '../components/RepositorySelect.vue'
import { DEFAULT_TASK_STATUSES, defaultTaskStatuses } from '../statuses'
import { store } from '../store'

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.projects = []
  store.projectFilter = []
  store.repositories = []
  store.statuses = defaultTaskStatuses()
  mocks.list.mockImplementation(async () => store.projects)
  mocks.repositoriesList.mockImplementation(async () => store.repositories)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('ProjectsView', () => {
  it('creates, edits, and deletes projects', async () => {
    store.projects = [{ id: 'p1', name: 'Atlas', description: 'map', task_count: 0 }]
    mocks.create.mockResolvedValue({ id: 'p2' })
    mocks.update.mockResolvedValue({})
    mocks.remove.mockResolvedValue()
    vi.stubGlobal('confirm', () => true)
    const wrapper = mount(ProjectsView)
    await flushPromises()
    expect(wrapper.text()).toContain('Atlas')
    expect(wrapper.text()).toContain('0 tasks')

    await wrapper.get('input[placeholder="Add a project by name…"]').setValue('Beacon')
    await wrapper.get('.btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith({
      name: 'Beacon',
      description: '',
      repository_ids: []
    })

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Edit')
      .trigger('click')
    await wrapper.get('.item input.input').setValue('Atlas v2')
    await wrapper.get('.item .btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith('p1', {
      name: 'Atlas v2',
      description: 'map',
      task_statuses: DEFAULT_TASK_STATUSES,
      repository_ids: []
    })

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete')
      .trigger('click')
    await flushPromises()
    expect(mocks.remove).toHaveBeenCalledWith('p1')
  })

  it('does not display project task statuses on the list card', async () => {
    store.projects = [
      {
        id: 'p1',
        name: 'Atlas',
        description: 'map',
        task_count: 0,
        task_statuses: [
          { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
          { value: 'done', label: 'Done', emoji: '✅', closed: true },
          { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
        ]
      }
    ]
    const wrapper = mount(ProjectsView)
    await flushPromises()
    expect(wrapper.text()).toContain('Atlas')
    expect(wrapper.text()).not.toContain('3 statuses')
    expect(wrapper.text()).not.toContain('Ready')
    expect(wrapper.find('.project-status-summary').exists()).toBe(false)
  })

  it('creates a project without statuses and edits its statuses later', async () => {
    store.statuses = [
      { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
      { value: 'done', label: 'Done', emoji: '✅', closed: true },
      { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
    ]
    mocks.create.mockResolvedValue({ id: 'p2' })
    mocks.update.mockResolvedValue({})
    const wrapper = mount(ProjectsView)
    await flushPromises()
    expect(wrapper.find('.project-statuses-new').exists()).toBe(false)

    await wrapper.get('input[placeholder="Add a project by name…"]').setValue('Atlas')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Add')
      .trigger('click')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith({
      name: 'Atlas',
      description: '',
      repository_ids: []
    })

    store.projects = [{ id: 'p1', name: 'Beacon', description: '', task_count: 0 }]
    const editing = mount(ProjectsView)
    await flushPromises()
    await editing
      .findAll('button')
      .find((b) => b.text() === 'Edit')
      .trigger('click')
    const rows = editing.findAll('.status-row')
    expect(rows.map((row) => row.findAll('input')[1].element.value)).toEqual(['Ready', 'Done', 'Archived'])

    await editing
      .findAll('button')
      .find((b) => b.text() === 'Add status')
      .trigger('click')
    const added = editing.findAll('.status-row').at(-1)
    await added.findAll('input')[1].setValue('Shipped')
    await editing.get('.item .btn.primary').trigger('click')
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

  it('associates new and edited projects with one or many repositories', async () => {
    store.repositories = [
      { id: 'r1', name: 'acme/api' },
      { id: 'r2', name: 'acme/web' }
    ]
    mocks.create.mockResolvedValue({ id: 'p2' })
    mocks.update.mockResolvedValue({})
    const wrapper = mount(ProjectsView)
    await flushPromises()

    await wrapper.get('input[placeholder="Add a project by name…"]').setValue('Atlas')
    await wrapper.findAllComponents(RepositorySelect)[0].vm.$emit('update:modelValue', ['r1', 'r2'])
    await flushPromises()
    await wrapper.findAll('.project-repositories-new .chip').at(0).find('.chip-x').trigger('click')
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Add')
      .trigger('click')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith(expect.objectContaining({ repository_ids: ['r2'] }))

    store.projects = [{ id: 'p1', name: 'Beacon', description: '', task_count: 0, repository_ids: ['r1', 'r2'] }]
    const editing = mount(ProjectsView)
    await flushPromises()
    expect(editing.text()).toContain('2 repos')
    expect(editing.text()).toContain('acme/api · acme/web')
    await editing
      .findAll('button')
      .find((b) => b.text() === 'Edit')
      .trigger('click')
    await editing.findAllComponents(RepositorySelect).at(-1).vm.$emit('update:modelValue', ['r1'])
    await flushPromises()
    await editing.get('.item .btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith('p1', expect.objectContaining({ repository_ids: ['r1'] }))
  })

  it('opens the task list filtered to a project', async () => {
    store.projects = [{ id: 'p1', name: 'Atlas', description: '', task_count: 1 }]
    const wrapper = mount(ProjectsView)
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Tasks')
      .trigger('click')
    expect(store.projectFilter).toEqual(['p1'])
    expect(mocks.push).toHaveBeenCalledWith('/')
  })
})
