import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  settingsGet: vi.fn(),
  settingsUpdate: vi.fn(),
  notify: vi.fn()
}))

vi.mock('../api', () => ({
  api: { settings: { get: mocks.settingsGet, update: mocks.settingsUpdate } }
}))

import SettingsStatuses from '../components/SettingsStatuses.vue'
import { defaultTaskStatuses, DEFAULT_TASK_STATUSES } from '../statuses'
import { store } from '../store'

const raw = JSON.stringify(DEFAULT_TASK_STATUSES)
const props = { defaults: { task_statuses: raw }, overrides: {} }

function button(wrapper, label) {
  return wrapper.findAll('button').find((entry) => entry.text() === label)
}

beforeEach(() => {
  vi.clearAllMocks()
  store.statuses = defaultTaskStatuses()
  vi.spyOn(store, 'notify').mockImplementation(mocks.notify)
  mocks.settingsGet.mockResolvedValue({ effective: { task_statuses: raw } })
  mocks.settingsUpdate.mockImplementation(async (body) => {
    mocks.settingsGet.mockResolvedValue({ effective: body })
    return { effective: body }
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  store.statuses = defaultTaskStatuses()
})

describe('SettingsStatuses', () => {
  it('lists every default status and locks the required ones', async () => {
    const wrapper = mount(SettingsStatuses, { props })
    await flushPromises()

    const rows = wrapper.findAll('.status-row')
    expect(rows).toHaveLength(DEFAULT_TASK_STATUSES.length)
    const done = rows.find((row) => row.find('code').exists() && row.find('code').text() === 'done')
    expect(done.find('.btn.danger').attributes('disabled')).toBeDefined()
    expect(done.find('input[type="checkbox"]').attributes('disabled')).toBeDefined()
  })

  it('adds a status and saves the ordered list', async () => {
    const wrapper = mount(SettingsStatuses, { props })
    await flushPromises()

    await button(wrapper, 'Add status').trigger('click')
    const rows = wrapper.findAll('.status-row')
    const added = rows[rows.length - 1]
    await added.findAll('input')[0].setValue('⏳')
    await added.findAll('input')[1].setValue('Waiting for deploy')
    await button(wrapper, 'Save statuses').trigger('click')
    await flushPromises()

    const saved = JSON.parse(mocks.settingsUpdate.mock.calls[0][0].task_statuses)
    expect(saved.at(-1)).toMatchObject({
      value: 'waiting_for_deploy',
      label: 'Waiting for deploy',
      emoji: '⏳',
      closed: false
    })
    expect(mocks.settingsUpdate).toHaveBeenCalledTimes(1)
  })

  it('reorders a status with the move buttons', async () => {
    const wrapper = mount(SettingsStatuses, { props })
    await flushPromises()

    await wrapper.findAll('.status-row')[0].findAll('button')[1].trigger('click')
    await button(wrapper, 'Save statuses').trigger('click')
    await flushPromises()

    const saved = JSON.parse(mocks.settingsUpdate.mock.calls[0][0].task_statuses)
    expect(saved[0].value).toBe('in_progress')
    expect(saved[1].value).toBe('open')
  })

  it('reports the API refusal when a status in use cannot be removed', async () => {
    mocks.settingsUpdate.mockRejectedValueOnce(new Error('Cannot remove a status still in use'))
    const wrapper = mount(SettingsStatuses, { props })
    await flushPromises()

    const doneIndex = DEFAULT_TASK_STATUSES.findIndex((status) => status.value === 'cancelled')
    await wrapper.findAll('.status-row')[doneIndex].find('.btn.danger').trigger('click')
    await button(wrapper, 'Save statuses').trigger('click')
    await flushPromises()

    expect(mocks.notify).toHaveBeenCalledWith('Cannot remove a status still in use', true)
  })
})
