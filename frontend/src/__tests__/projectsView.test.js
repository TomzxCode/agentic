import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
  push: vi.fn()
}))

vi.mock('../api', () => ({
  api: {
    projects: {
      list: mocks.list,
      create: mocks.create,
      update: mocks.update,
      remove: mocks.remove
    }
  }
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))

import ProjectsView from '../views/ProjectsView.vue'
import { DEFAULT_TASK_STATUSES, defaultTaskStatuses } from '../statuses'
import { store } from '../store'

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.projects = []
  store.projectFilter = []
  store.statuses = defaultTaskStatuses()
  mocks.list.mockImplementation(async () => store.projects)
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
      task_statuses: DEFAULT_TASK_STATUSES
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
      task_statuses: DEFAULT_TASK_STATUSES
    })

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete')
      .trigger('click')
    await flushPromises()
    expect(mocks.remove).toHaveBeenCalledWith('p1')
  })

  it('starts a new project from the current status set and edits its statuses', async () => {
    store.statuses = [
      { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
      { value: 'done', label: 'Done', emoji: '✅', closed: true },
      { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
    ]
    mocks.create.mockResolvedValue({ id: 'p2' })
    const wrapper = mount(ProjectsView)
    await flushPromises()
    const rows = wrapper.findAll('.project-statuses-new .status-row')
    expect(rows.map((row) => row.findAll('input')[1].element.value)).toEqual(['Ready', 'Done', 'Archived'])

    await wrapper
      .findAll('.project-statuses-new button')
      .find((b) => b.text() === 'Add status')
      .trigger('click')
    const added = wrapper.findAll('.project-statuses-new .status-row').at(-1)
    await added.findAll('input')[1].setValue('Shipped')
    await wrapper.get('input[placeholder="Add a project by name…"]').setValue('Atlas')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Add')
      .trigger('click')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Atlas',
        task_statuses: [
          expect.objectContaining({ value: 'ready' }),
          expect.objectContaining({ value: 'done' }),
          expect.objectContaining({ value: 'archived' }),
          expect.objectContaining({ value: 'shipped', label: 'Shipped' })
        ]
      })
    )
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
