import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  create: vi.fn(),
  remove: vi.fn(),
  repositoriesList: vi.fn(),
  harnessesList: vi.fn(),
  push: vi.fn()
}))

vi.mock('../api', () => ({
  api: {
    projects: {
      list: mocks.list,
      create: mocks.create,
      remove: mocks.remove
    },
    repositories: {
      list: mocks.repositoriesList
    },
    harnesses: {
      list: mocks.harnessesList
    }
  }
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))

import ProjectsView from '../views/ProjectsView.vue'
import { store } from '../store'

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.projects = []
  store.projectFilter = []
  store.repositories = []
  store.harnesses = []
  mocks.list.mockImplementation(async () => store.projects)
  mocks.repositoriesList.mockImplementation(async () => store.repositories)
  mocks.harnessesList.mockImplementation(async () => store.harnesses)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('ProjectsView', () => {
  it('creates, opens for editing, and deletes projects', async () => {
    store.projects = [{ id: 'p1', name: 'Atlas', description: 'map', task_count: 0 }]
    mocks.create.mockResolvedValue({ id: 'p2' })
    mocks.remove.mockResolvedValue()
    vi.stubGlobal('confirm', () => true)
    const wrapper = mount(ProjectsView)
    await flushPromises()
    expect(wrapper.text()).toContain('Atlas')
    expect(wrapper.text()).toContain('0 tasks')
    expect(wrapper.find('input[placeholder="Default executor"]').exists()).toBe(false)
    expect(wrapper.find('input[placeholder="Default model"]').exists()).toBe(false)
    expect(wrapper.find('.project-repositories-new').exists()).toBe(false)

    await wrapper.get('input[placeholder="Add a project by name…"]').setValue('Beacon')
    await wrapper.get('.btn.primary').trigger('click')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith({
      name: 'Beacon',
      description: ''
    })

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Edit')
      .trigger('click')
    expect(mocks.push).toHaveBeenCalledWith('/projects/p1')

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

  it('does not show status editors on the list view', async () => {
    store.projects = [{ id: 'p1', name: 'Atlas', description: '', task_count: 0 }]
    const wrapper = mount(ProjectsView)
    await flushPromises()
    expect(wrapper.find('.project-statuses-new').exists()).toBe(false)
    expect(wrapper.find('.status-row').exists()).toBe(false)
    expect(wrapper.find('.project-statuses-heading').exists()).toBe(false)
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
