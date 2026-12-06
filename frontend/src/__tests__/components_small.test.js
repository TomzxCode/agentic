import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import DeadlinePicker from '../components/DeadlinePicker.vue'
import WaitingOnSelect from '../components/WaitingOnSelect.vue'
import StatusIcon from '../components/StatusIcon.vue'
import StatusSelect from '../components/StatusSelect.vue'
import PriorityIcon from '../components/PriorityIcon.vue'
import SessionLinks from '../components/SessionLinks.vue'
import TimelinePanel from '../components/TimelinePanel.vue'
import { store } from '../store'

afterEach(() => {
  vi.unstubAllGlobals()
  store.toast = null
  store.items = []
  store.people = []
})

const RouterLinkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }
const routerStub = { global: { stubs: { RouterLink: RouterLinkStub } } }

describe('StatusIcon', () => {
  it('renders the status class and an accessible label', () => {
    const cases = [
      ['done', 'st-done'],
      ['rework', 'st-rework'],
      ['blocked_on_human', 'st-blocked_on_human'],
      ['blocked_on_dependencies', 'st-blocked_on_dependencies'],
      ['in_progress', 'st-in_progress'],
      ['in_review', 'st-in_review'],
      ['merging', 'st-merging'],
      ['cancelled', 'st-cancelled'],
      ['archived', 'st-archived'],
      ['open', 'st-open']
    ]
    for (const [status, cls] of cases) {
      const wrapper = mount(StatusIcon, { props: { status, label: 'L' } })
      expect(wrapper.classes()).toContain(cls)
      expect(wrapper.attributes('title')).toBe('L')
      expect(wrapper.attributes('aria-label')).toBe('L')
    }
  })

  it('defaults to open and uses the status when no label is given', () => {
    const wrapper = mount(StatusIcon)
    expect(wrapper.classes()).toContain('st-open')
    expect(wrapper.attributes('title')).toBe('open')
  })
})

describe('StatusSelect', () => {
  it('renders the icon status picker and emits the chosen status', async () => {
    const wrapper = mount(StatusSelect, { props: { modelValue: 'open' } })
    expect(wrapper.get('.task-status-select').exists()).toBe(true)
    await wrapper.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((option) => option.text().includes('Blocked on human'))
      .trigger('click')
    expect(wrapper.emitted('update:modelValue')[0]).toEqual(['blocked_on_human'])
  })
})

describe('WaitingOnSelect', () => {
  it('picks a person and emits the id', async () => {
    store.people = [
      { id: 'p1', name: 'Ada' },
      { id: 'p2', name: 'Bob' }
    ]
    const wrapper = mount(WaitingOnSelect, { props: { modelValue: null } })
    await wrapper.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((option) => option.text().includes('Ada'))
      .trigger('click')
    expect(wrapper.emitted('person')[0]).toEqual(['p1'])
  })

  it('shows the waiting person, a check-back picker, and a clear action', () => {
    store.people = [{ id: 'p1', name: 'Ada' }]
    const wrapper = mount(WaitingOnSelect, {
      props: { modelValue: 'p1', name: 'Ada', followUpAt: '2026-10-21T12:00:00Z' }
    })
    expect(wrapper.text()).toContain('Ada')
    expect(wrapper.find('.deadline').exists()).toBe(true)
    wrapper.get('.chip-x').trigger('click')
    expect(wrapper.emitted('person')[0]).toEqual([null])
  })
})

describe('PriorityIcon', () => {
  it('renders the priority class and an accessible label', () => {
    const cases = [
      [0, 'prio-low'],
      [1, 'prio-medium'],
      [2, 'prio-high'],
      [3, 'prio-urgent']
    ]
    for (const [priority, cls] of cases) {
      const wrapper = mount(PriorityIcon, { props: { priority, label: 'L' } })
      expect(wrapper.classes()).toContain(cls)
      expect(wrapper.attributes('title')).toBe('L')
      expect(wrapper.attributes('aria-label')).toBe('L')
    }
  })

  it('defaults to high and uses the level when no label is given', () => {
    const wrapper = mount(PriorityIcon)
    expect(wrapper.classes()).toContain('prio-high')
    expect(wrapper.attributes('title')).toBe('high')
  })
})

describe('SessionLinks', () => {
  it('renders nothing when there are no links', () => {
    const wrapper = mount(SessionLinks, { props: { links: [] } })
    expect(wrapper.find('.session-links').exists()).toBe(false)
  })

  it('renders url links and the copyable command', () => {
    const links = [
      { id: 'openchamber', label: 'Open in OpenChamber', url: 'http://oc/?session=1' },
      { id: 'command', label: 'Resume command', command: 'opencode --session 1' }
    ]
    const wrapper = mount(SessionLinks, { props: { links } })
    expect(wrapper.get('a').attributes('href')).toBe('http://oc/?session=1')
    expect(wrapper.get('.cmd').text()).toContain('opencode --session 1')
  })

  it('copies the resume command and notifies', async () => {
    const writeText = vi.fn().mockResolvedValue()
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const wrapper = mount(SessionLinks, { props: { links: [{ id: 'command', label: 'R', command: 'go' }] } })
    await wrapper.get('button').trigger('click')
    expect(writeText).toHaveBeenCalledWith('go')
    expect(store.toast).toEqual({ message: 'Copied to clipboard', isError: false })
  })

  it('notifies when copying fails', async () => {
    vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn().mockRejectedValue(new Error('nope')) } })
    const wrapper = mount(SessionLinks, { props: { links: [{ id: 'command', label: 'R', command: 'go' }] } })
    await wrapper.get('button').trigger('click')
    expect(store.toast).toEqual({ message: 'Copy failed', isError: true })
  })

  it('hides the command block in compact mode', () => {
    const wrapper = mount(SessionLinks, {
      props: { compact: true, links: [{ id: 'command', label: 'R', command: 'go' }] }
    })
    expect(wrapper.find('.cmd').exists()).toBe(false)
    expect(wrapper.get('button').text()).toContain('Resume')
  })
})

describe('TimelinePanel', () => {
  const event = (over) => ({
    id: 'e1',
    type: 'updated',
    message: 'Updated: title',
    created_at: new Date().toISOString(),
    client: 'web',
    actor: 'human',
    data_json: { changes: { title: { from: 'A', to: 'B' } } },
    ...over
  })

  it('shows an empty state', () => {
    const wrapper = mount(TimelinePanel, { props: { events: [] } })
    expect(wrapper.text()).toContain('Nothing yet')
    expect(wrapper.find('.gantt').exists()).toBe(false)
  })

  it('renders a before/after change', () => {
    const wrapper = mount(TimelinePanel, { props: { events: [event()] } })
    expect(wrapper.text()).toContain('title')
    expect(wrapper.text()).toContain('A')
    expect(wrapper.text()).toContain('B')
  })

  it('renders a priority change by name, not number', () => {
    const wrapper = mount(TimelinePanel, {
      props: { events: [event({ data_json: { changes: { priority: { from: 1, to: 3 } } } })] }
    })
    const change = wrapper.get('.change')
    expect(change.text()).toContain('medium')
    expect(change.text()).toContain('urgent')
    expect(change.text()).not.toContain('1')
    expect(change.text()).not.toContain('3')
  })

  it('draws a one-row gantt with a marker per event', () => {
    const task = {
      id: 't1',
      title: 'Task One',
      status: 'in_progress',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T12:00:00Z'
    }
    const wrapper = mount(TimelinePanel, { props: { events: [event()], task } })
    expect(wrapper.find('.gantt').exists()).toBe(true)
    expect(wrapper.find('.gantt.compact').exists()).toBe(true)
    expect(wrapper.findAll('.gantt-marker')).toHaveLength(1)
    expect(wrapper.find('.gantt-bar').exists()).toBe(true)
  })

  it('jumps to the matching event when its marker is clicked', async () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    try {
      const task = {
        id: 't1',
        title: 'Task One',
        status: 'in_progress',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T12:00:00Z'
      }
      const wrapper = mount(TimelinePanel, { props: { events: [event()], task } })
      await wrapper.find('button.gantt-marker').trigger('click')
      await flushPromises()
      expect(scroll).toHaveBeenCalled()
      expect(wrapper.find('.timeline li.highlight').exists()).toBe(true)
    } finally {
      delete Element.prototype.scrollIntoView
    }
  })

  it('resolves relationship ids through the store, shows empty values, and truncates long text', () => {
    store.repositories = [{ id: 'r1', name: 'Repo One' }]
    const long = 'x'.repeat(200)
    const wrapper = mount(TimelinePanel, {
      props: {
        events: [
          event({
            data_json: {
              changes: { repository_id: { from: null, to: 'r1' }, summary: { from: '', to: long } }
            }
          })
        ]
      }
    })
    expect(wrapper.text()).toContain('Repo One')
    expect(wrapper.text()).toContain('(empty)')
    expect(wrapper.text()).toContain('…')
  })

  it('shows how the event entered the system', () => {
    const wrapper = mount(TimelinePanel, {
      props: { events: [event({ client: 'cli', actor: 'agent' })] }
    })
    expect(wrapper.text()).toContain('cli · agent')
  })

  it('ignores malformed change data', () => {
    const wrapper = mount(TimelinePanel, { props: { events: [event({ data_json: { changes: 'nope' } })] } })
    expect(wrapper.find('.changes').exists()).toBe(false)
  })

  it('links an item event to the item view when the item still exists', () => {
    store.items = [{ id: 'i1', source: 'github', title: 'Fix the bug' }]
    const wrapper = mount(TimelinePanel, {
      props: {
        events: [
          event({
            type: 'item_added',
            message: 'Associated [github] Fix the bug',
            data_json: { item_id: 'i1' }
          })
        ]
      },
      ...routerStub
    })
    const link = wrapper.get('.timeline a')
    expect(link.attributes('href')).toBe('/items/i1')
    expect(link.text()).toBe('Associated [github] Fix the bug')
  })

  it('leaves an item event as plain text when the item no longer exists', () => {
    store.items = []
    const wrapper = mount(TimelinePanel, {
      props: {
        events: [event({ type: 'item_removed', message: 'Item unassociated', data_json: { item_id: 'gone' } })]
      },
      ...routerStub
    })
    expect(wrapper.find('.timeline a').exists()).toBe(false)
    expect(wrapper.text()).toContain('Item unassociated')
  })
})

describe('DeadlinePicker', () => {
  it('shows the placeholder when no deadline is set', () => {
    const wrapper = mount(DeadlinePicker, { props: { modelValue: null } })
    expect(wrapper.find('.deadline-btn').text()).toContain('Set deadline')
    expect(wrapper.find('.badge').exists()).toBe(false)
  })

  it('shows an overdue state and clears on the clear button', async () => {
    const wrapper = mount(DeadlinePicker, {
      props: { modelValue: new Date(Date.now() - 3_600_000).toISOString() }
    })
    expect(wrapper.find('.badge').text()).toContain('Overdue')

    await wrapper.find('.chip-x').trigger('click')
    expect(wrapper.emitted('update:modelValue')[0]).toEqual([null])
  })

  it('opens an input and emits the picked value as ISO', async () => {
    const wrapper = mount(DeadlinePicker, { props: { modelValue: null } })
    await wrapper.find('.deadline-btn').trigger('click')
    const input = wrapper.find('input[type="datetime-local"]')
    expect(input.exists()).toBe(true)

    await input.setValue('2030-01-02T09:30')
    await input.trigger('keydown', { key: 'Enter' })
    const [emitted] = wrapper.emitted('update:modelValue')[0]
    expect(new Date(emitted).toISOString()).toBe(emitted)
    expect(new Date(emitted).getMinutes()).toBe(30)
  })

  it('defaults a new deadline to 17:00 so only the date needs choosing', async () => {
    const wrapper = mount(DeadlinePicker, { props: { modelValue: null } })
    await wrapper.find('.deadline-btn').trigger('click')
    expect(wrapper.find('input[type="datetime-local"]').element.value).toMatch(/T17:00$/)
  })

  it('keeps an existing deadline time when reopening', async () => {
    const iso = new Date(2030, 4, 1, 8, 15).toISOString()
    const wrapper = mount(DeadlinePicker, { props: { modelValue: iso } })
    await wrapper.find('.deadline-btn').trigger('click')
    expect(wrapper.find('input[type="datetime-local"]').element.value).toBe('2030-05-01T08:15')
  })

  it('does not set a deadline when dismissed without a change', async () => {
    const wrapper = mount(DeadlinePicker, { props: { modelValue: null } })
    await wrapper.find('.deadline-btn').trigger('click')
    await wrapper.find('input[type="datetime-local"]').trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })
})
