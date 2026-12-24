import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, reactive } from 'vue'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  itemsList: vi.fn(),
  itemsRefresh: vi.fn(),
  itemsRemove: vi.fn(),
  tasksAssociate: vi.fn(),
  tasksUpdate: vi.fn(),
  tasksBulkUpdate: vi.fn(),
  tasksBulkRemove: vi.fn(),
  ganttGet: vi.fn(),
  peopleList: vi.fn(),
  taskViewsList: vi.fn(),
  taskViewsCreate: vi.fn(),
  taskViewsUpdate: vi.fn(),
  taskViewsRemove: vi.fn(),
  push: vi.fn(),
  replace: vi.fn()
}))

const route = reactive({ fullPath: '/', path: '/', query: {} })

vi.mock('../api', () => ({
  api: {
    items: { list: mocks.itemsList, refresh: mocks.itemsRefresh, remove: mocks.itemsRemove },
    tasks: {
      associate: mocks.tasksAssociate,
      update: mocks.tasksUpdate,
      bulkUpdate: mocks.tasksBulkUpdate,
      bulkRemove: mocks.tasksBulkRemove
    },
    gantt: { get: mocks.ganttGet },
    people: { list: mocks.peopleList },
    taskViews: {
      list: mocks.taskViewsList,
      create: mocks.taskViewsCreate,
      update: mocks.taskViewsUpdate,
      remove: mocks.taskViewsRemove
    }
  }
}))

vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: mocks.push, replace: mocks.replace })
}))

import TasksView from '../views/TasksView.vue'
import { store } from '../store'
import { TASK_COLUMNS, normalizeTaskColumns } from '../taskColumns'
import { normalizeTaskViewConfig } from '../taskViews'

const RouterLinkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

const stub = { global: { stubs: { RouterLink: RouterLinkStub } } }

async function openFilters(wrapper) {
  const button = wrapper.findAll('button').find((b) => b.text().startsWith('Filters'))
  await button.trigger('click')
}

async function openDisplay(wrapper) {
  const button = wrapper.findAll('button').find((b) => b.text() === 'Display')
  await button.trigger('click')
}

async function clickFilter(wrapper, label, text) {
  const group = wrapper.get(`[aria-label="${label}"]`)
  await group
    .findAll('button')
    .find((button) => button.text().includes(text))
    .trigger('click')
}

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.searchFilter = ''
  store.tagFilter = []
  store.personFilter = []
  store.statusFilter = []
  store.priorityFilter = []
  store.repositoryFilter = []
  store.projectFilter = []
  store.harnessFilter = []
  store.modelFilter = []
  store.requesterFilter = []
  store.deadlineFilter = []
  store.stateFilter = []
  store.groupBy = ''
  store.subGroupBy = ''
  store.taskSortBy = 'updated'
  store.taskSortDir = 'desc'
  store.taskColumns = normalizeTaskColumns(null)
  store.deadlineWindow = 7
  store.taskViews = []
  store.activeTaskViewId = ''
  store.lastTaskViewId = ''
  store.defaultTaskViewConfig = null
  store.tags = []
  store.people = []
  store.repositories = []
  store.projects = []
  store.harnesses = []
  route.fullPath = '/'
  route.path = '/'
  route.query = {}
  localStorage.clear()
  mocks.taskViewsList.mockReset()
  mocks.taskViewsCreate.mockReset()
  mocks.taskViewsUpdate.mockReset()
  mocks.taskViewsRemove.mockReset()
  mocks.replace.mockReset()
  mocks.taskViewsList.mockImplementation(async () => store.taskViews)
  mocks.replace.mockImplementation(async (to) => {
    route.query = { ...(to?.query || {}) }
  })
  mocks.peopleList.mockResolvedValue([])
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('TasksView', () => {
  beforeEach(() => {
    vi.spyOn(store, 'loadTasks').mockResolvedValue()
  })

  it('counts statuses and lists in-flight tasks by default', async () => {
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 2,
        title: 'One',
        summary: 's',
        next_steps: [{ text: 'n', done: false }],
        updated_at: null
      },
      { id: 't2', status: 'in_progress', priority: 3, title: 'Two', next_steps: [], updated_at: null },
      { id: 't3', status: 'done', priority: 1, title: 'Three', next_steps: [], updated_at: null }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    expect(wrapper.text()).toContain('Open 1')
    expect(wrapper.text()).toContain('In progress 1')
    expect(wrapper.text()).toContain('Done 1')
    expect(store.loadTasks).toHaveBeenCalled()

    expect(wrapper.find('.task-table').exists()).toBe(true)
    expect(wrapper.findAll('.task-table thead th').map((th) => th.text())).toContain('Title')
    const rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.some((text) => text.includes('One'))).toBe(true)
    expect(rows.some((text) => text.includes('Three'))).toBe(false)
  })

  it('filters the list by status from the badges at the top', async () => {
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null },
      { id: 't2', status: 'blocked_on_human', priority: 1, title: 'Two', next_steps: [], updated_at: null },
      { id: 't3', status: 'done', priority: 3, title: 'Three', next_steps: [], updated_at: null }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    const badges = wrapper.findAll('.status-badge')
    expect(badges.map((b) => b.text())).toEqual([
      '⚪ Open 1',
      '🔵 In progress 0',
      '👀 In review 0',
      '🔁 Rework 0',
      '🙋 Blocked on human 1',
      '⛓️ Blocked on dependencies 0',
      '🔀 Merging 0',
      '✅ Done 1',
      '🚫 Cancelled 0',
      '📦 Archived 0'
    ])

    // Clicking "Blocked on human" narrows the list to those tasks and reads as active.
    await badges[4].trigger('click')
    expect(store.statusFilter).toEqual(['blocked_on_human'])
    let rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.some((text) => text.includes('Two'))).toBe(true)
    expect(rows.some((text) => text.includes('One'))).toBe(false)
    expect(wrapper.get('.status-badge.active').text()).toContain('Blocked on human')

    // Adding another status widens the list to any selected status.
    await badges[0].trigger('click')
    expect(store.statusFilter).toEqual(['blocked_on_human', 'open'])
    rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.some((text) => text.includes('One'))).toBe(true)
    expect(rows.some((text) => text.includes('Two'))).toBe(true)

    // Clicking both active badges again returns to the in-flight list.
    await wrapper.get('.status-badge.active').trigger('click')
    await wrapper.get('.status-badge.active').trigger('click')
    expect(store.statusFilter).toEqual([])
    rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.some((text) => text.includes('One'))).toBe(true)
    expect(rows.some((text) => text.includes('Three'))).toBe(false)

    // "Done" is normally hidden, so its badge is the only way to see those tasks.
    await wrapper.findAll('.status-badge')[7].trigger('click')
    expect(store.statusFilter).toEqual(['done'])
    rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows).toHaveLength(1)
    expect(rows[0]).toContain('Three')
  })

  it('shows a status-specific empty state and clears it', async () => {
    store.statusFilter = ['blocked_on_human']
    store.tasks = [{ id: 't1', status: 'open', title: 'One', next_steps: [], updated_at: null }]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(wrapper.text()).toContain('No blocked on human tasks')
    await wrapper.get('.panel .btn.ghost').trigger('click')
    expect(store.statusFilter).toEqual([])
  })

  it('shows how long ago each task was created alongside its last update', async () => {
    const ago = (ms) => new Date(Date.now() - ms).toISOString()
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        title: 'Old but active',
        next_steps: [],
        created_at: ago(3 * 86400_000),
        updated_at: ago(5 * 60_000)
      },
      {
        id: 't2',
        status: 'open',
        title: 'Fresh',
        next_steps: [],
        created_at: ago(5 * 60_000),
        updated_at: ago(5 * 60_000)
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows[0]).toContain('created 3d ago · updated 5m ago')
    // Not touched since it was created: the two collapse into one.
    expect(rows[1]).toContain('created 5m ago')
    expect(rows[1]).not.toContain('updated')
  })

  it('filters tasks by project and shows a project chip on each row', async () => {
    store.projects = [
      { id: 'p1', name: 'Atlas' },
      { id: 'p2', name: 'Beacon' }
    ]
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        title: 'Mapped',
        project_id: 'p1',
        project_name: 'Atlas',
        next_steps: [],
        updated_at: null
      },
      { id: 't2', status: 'open', title: 'Other', project_id: 'p2', project_name: 'Beacon', next_steps: [] }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    const rows = () => wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows()).toHaveLength(2)
    await clickFilter(wrapper, 'Filter by project', 'Atlas')
    expect(store.projectFilter).toEqual(['p1'])
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Mapped')

    await wrapper.get('[aria-label="Filter by project"] .tag-filter').trigger('click')
    expect(store.projectFilter).toEqual([])
    expect(rows()).toHaveLength(2)
  })

  it('shows the getting-started panel when nothing is in flight', async () => {
    store.tasks = []
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    expect(wrapper.text()).toContain('Get started')
  })

  it('filters tasks by every task field and clears them together', async () => {
    const past = new Date(Date.now() - 86400000).toISOString()
    const soon = new Date(Date.now() + 2 * 86400000).toISOString()
    const snoozed = new Date(Date.now() + 86400000).toISOString()
    store.people = [
      { id: 'p1', name: 'Ada' },
      { id: 'p2', name: 'Grace' }
    ]
    mocks.peopleList.mockResolvedValue(store.people)
    store.repositories = [
      { id: 'r1', name: 'alpha' },
      { id: 'r2', name: 'beta' }
    ]
    store.harnesses = [{ id: 'h1', name: 'opencode' }]
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 3,
        title: 'Urgent bug',
        summary: 'ingest failure',
        repository_ids: ['r1'],
        harness_id: 'h1',
        model: 'zai/glm',
        requester_ids: ['p1'],
        deadline: past,
        next_steps: [],
        updated_at: null
      },
      {
        id: 't2',
        status: 'open',
        priority: 1,
        title: 'Waiting on Grace',
        repository_ids: ['r2'],
        requester_ids: ['p2'],
        deadline: soon,
        waiting_on_person_id: 'p2',
        waiting_on_name: 'Grace',
        next_steps: [],
        updated_at: null
      },
      {
        id: 't3',
        status: 'in_progress',
        priority: 2,
        title: 'Snoozed one',
        snoozed_until: snoozed,
        next_steps: [],
        updated_at: null
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    const rows = () => wrapper.findAll('.select-item').map((item) => item.text())
    const clear = () =>
      wrapper
        .findAll('button')
        .find((b) => b.text() === 'Clear filters')
        .trigger('click')

    await wrapper.get('input[aria-label="Search tasks"]').setValue('ingest')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Urgent bug')
    await clear()

    await clickFilter(wrapper, 'Filter by priority', 'Urgent')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Urgent bug')
    await clear()

    await clickFilter(wrapper, 'Filter by repository', 'beta')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Waiting on Grace')
    await clear()

    await clickFilter(wrapper, 'Filter by executor', 'opencode')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Urgent bug')
    await clear()

    await clickFilter(wrapper, 'Filter by model', 'zai/glm')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Urgent bug')
    await clear()

    await clickFilter(wrapper, 'Filter by requester', 'Grace')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Waiting on Grace')
    await clear()

    await clickFilter(wrapper, 'Filter by deadline', 'Overdue')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Urgent bug')
    await clear()

    await clickFilter(wrapper, 'Filter by deadline', 'Due soon')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Waiting on Grace')
    await clear()

    await clickFilter(wrapper, 'Filter by deadline', 'No deadline')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Snoozed one')
    await clear()

    await clickFilter(wrapper, 'Filter by state', 'Waiting')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Waiting on Grace')
    await clear()

    await clickFilter(wrapper, 'Filter by state', 'Snoozed')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Snoozed one')
    await clear()

    expect(wrapper.text()).toContain('Urgent bug')
    expect(wrapper.text()).toContain('Waiting on Grace')
    expect(wrapper.text()).toContain('Snoozed one')
  })

  it('combines multiple values within a filter and ANDs separate filters', async () => {
    store.tags = [
      { name: 'bug', count: 2 },
      { name: 'ui', count: 1 }
    ]
    store.tasks = [
      { id: 't1', status: 'open', priority: 3, title: 'Urgent bug', tags: ['bug'], next_steps: [], updated_at: null },
      { id: 't2', status: 'open', priority: 0, title: 'Low UI', tags: ['ui'], next_steps: [], updated_at: null },
      {
        id: 't3',
        status: 'in_progress',
        priority: 3,
        title: 'Urgent bug two',
        tags: ['bug'],
        next_steps: [],
        updated_at: null
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)
    const titles = () =>
      wrapper
        .findAll('.select-item .title')
        .map((title) => title.text())
        .sort()

    await clickFilter(wrapper, 'Filter by priority', 'Urgent')
    expect(store.priorityFilter).toEqual(['3'])
    expect(titles()).toEqual(['Urgent bug', 'Urgent bug two'])

    await clickFilter(wrapper, 'Filter by priority', 'Low')
    expect(store.priorityFilter).toEqual(['3', '0'])
    expect(titles()).toEqual(['Low UI', 'Urgent bug', 'Urgent bug two'])

    await clickFilter(wrapper, 'Filter by tag', 'bug')
    expect(store.tagFilter).toEqual(['bug'])
    expect(titles()).toEqual(['Urgent bug', 'Urgent bug two'])

    await clickFilter(wrapper, 'Filter by tag', 'ui')
    expect(store.tagFilter).toEqual(['bug', 'ui'])
    expect(titles()).toEqual(['Low UI', 'Urgent bug', 'Urgent bug two'])

    await clickFilter(wrapper, 'Filter by status', 'Open')
    expect(store.statusFilter).toEqual(['open'])
    expect(titles()).toEqual(['Low UI', 'Urgent bug'])

    await clickFilter(wrapper, 'Filter by status', 'In progress')
    expect(store.statusFilter).toEqual(['open', 'in_progress'])
    expect(titles()).toEqual(['Low UI', 'Urgent bug', 'Urgent bug two'])

    // Each facet's All button clears only that facet.
    await wrapper.get('[aria-label="Filter by priority"] .tag-filter').trigger('click')
    expect(store.priorityFilter).toEqual([])
    expect(store.tagFilter).toEqual(['bug', 'ui'])
  })

  it('sorts the list from the Sort by control and remembers the direction', async () => {
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 2,
        title: 'Beta',
        updated_at: '2026-01-02T00:00:00Z',
        next_steps: []
      },
      {
        id: 't2',
        status: 'open',
        priority: 3,
        title: 'Alpha',
        updated_at: '2026-01-01T00:00:00Z',
        next_steps: []
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openDisplay(wrapper)

    // Default order is newest update first.
    let rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows[0]).toContain('Beta')
    expect(rows[1]).toContain('Alpha')

    await wrapper.get('select[aria-label="Sort tasks by"]').setValue('priority')
    expect(store.taskSortBy).toBe('priority')
    expect(localStorage.getItem('agentic.taskSortBy')).toBe('priority')
    rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows[0]).toContain('Alpha')
    expect(rows[1]).toContain('Beta')

    await wrapper.get('button[aria-label="Sort ascending"]').trigger('click')
    expect(store.taskSortDir).toBe('asc')
    expect(localStorage.getItem('agentic.taskSortDir')).toBe('asc')
    rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows[0]).toContain('Beta')
    expect(rows[1]).toContain('Alpha')
  })

  it('sorts within groups', async () => {
    store.groupBy = 'status'
    store.tasks = [
      { id: 't1', status: 'open', priority: 1, title: 'Medium', updated_at: '2026-01-02T00:00:00Z', next_steps: [] },
      { id: 't2', status: 'open', priority: 3, title: 'Urgent', updated_at: '2026-01-01T00:00:00Z', next_steps: [] },
      { id: 't3', status: 'in_progress', priority: 0, title: 'Low', updated_at: '2026-01-03T00:00:00Z', next_steps: [] }
    ]
    store.taskSortBy = 'priority'
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.map((text) => ['Urgent', 'Medium', 'Low'].find((title) => text.includes(title)))).toEqual([
      'Urgent',
      'Medium',
      'Low'
    ])
  })

  it('keeps the filters in a popup that closes on an outside click', async () => {
    store.tasks = [{ id: 't1', status: 'open', title: 'One', next_steps: [], updated_at: null }]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(wrapper.find('[aria-label="Filters"]').exists()).toBe(false)
    await openFilters(wrapper)
    expect(wrapper.get('[aria-label="Filters"]').exists()).toBe(true)
    expect(wrapper.get('button[aria-expanded="true"]').text()).toContain('Filters')

    document.body.click()
    await nextTick()
    expect(wrapper.find('[aria-label="Filters"]').exists()).toBe(false)
  })

  it('hides and reorders task row columns from the display options popup', async () => {
    store.people = [{ id: 'p1', name: 'Ada' }]
    mocks.peopleList.mockResolvedValue(store.people)
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 3,
        title: 'One',
        tags: ['bug'],
        person_ids: ['p1'],
        next_checklist_item: 'next',
        updated_at: '2026-01-01T00:00:00Z',
        created_at: '2026-01-01T00:00:00Z',
        next_steps: []
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openDisplay(wrapper)

    const popup = wrapper.get('[aria-label="Display options"]')
    expect(popup.text()).toContain('Group by')
    expect(popup.text()).toContain('Sort by')
    expect(TASK_COLUMNS.map((column) => column.label).every((label) => popup.text().includes(label))).toBe(true)
    expect(popup.findAll('.task-column-option button[aria-label^="Move "]')).toHaveLength(0)
    expect(wrapper.find('.select-item .tag-chip').exists()).toBe(true)

    const tagsOption = popup.findAll('.task-column-option').find((row) => row.text().includes('Tags'))
    await tagsOption.get('input[type="checkbox"]').setValue(false)
    expect(store.taskColumns.find((column) => column.id === 'tags').visible).toBe(false)
    expect(wrapper.find('.select-item .tag-chip').exists()).toBe(false)
    expect(wrapper.findAll('.task-table thead th').map((th) => th.text())).not.toContain('Tags')
    expect(localStorage.getItem('agentic.taskColumns')).toContain('"id":"tags","visible":false')

    const headers = wrapper.findAll('.task-table thead th').map((th) => th.text())
    expect(headers.slice(0, 4)).toEqual(['', 'Status', 'Priority', 'Title'])

    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Reset columns')
      .trigger('click')
    expect(store.taskColumns.find((column) => column.id === 'tags').visible).toBe(true)
    expect(store.taskColumns.slice(0, 3).map((column) => column.id)).toEqual(['status', 'priority', 'title'])
  })

  it('lets each filter find its options through its own search box', async () => {
    const past = new Date(Date.now() - 86400000).toISOString()
    const snoozed = new Date(Date.now() + 86400000).toISOString()
    store.people = [
      { id: 'p1', name: 'Ada' },
      { id: 'p2', name: 'Grace' }
    ]
    mocks.peopleList.mockResolvedValue(store.people)
    store.tags = [
      { name: 'bug', count: 1 },
      { name: 'ui', count: 1 }
    ]
    store.repositories = [
      { id: 'r1', name: 'alpha' },
      { id: 'r2', name: 'beta' }
    ]
    store.harnesses = [
      { id: 'h1', name: 'opencode' },
      { id: 'h2', name: 'pi' }
    ]
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 3,
        title: 'One',
        tags: ['bug'],
        person_ids: ['p1'],
        requester_ids: ['p2'],
        repository_ids: ['r1'],
        harness_id: 'h1',
        model: 'zai/glm',
        deadline: past,
        next_steps: [],
        updated_at: null
      },
      {
        id: 't2',
        status: 'in_progress',
        priority: 0,
        title: 'Two',
        tags: ['ui'],
        person_ids: ['p2'],
        requester_ids: ['p1'],
        repository_ids: ['r2'],
        harness_id: 'h2',
        model: 'openai/gpt',
        snoozed_until: snoozed,
        next_steps: [],
        updated_at: null
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    expect(wrapper.findAll('.task-option-search')).toHaveLength(10)
    const optionTexts = (label) =>
      wrapper
        .get(`[aria-label="Filter by ${label}"]`)
        .findAll('button')
        .map((button) => button.text().toLowerCase())
    const search = (label, value) => wrapper.get(`input[aria-label="Search ${label} options"]`).setValue(value)

    await search('tag', 'ui')
    expect(optionTexts('tag').some((text) => text.includes('bug'))).toBe(false)
    expect(optionTexts('tag').some((text) => text.includes('ui'))).toBe(true)
    await search('tag', 'zzz')
    expect(optionTexts('tag').every((text) => text.includes('all'))).toBe(true)
    expect(wrapper.text()).toContain('No tags match "zzz".')

    await search('person', 'ada')
    expect(optionTexts('person').some((text) => text.includes('grace'))).toBe(false)
    expect(optionTexts('person').some((text) => text.includes('ada'))).toBe(true)

    await search('status', 'progress')
    expect(optionTexts('status').some((text) => text.includes('open 1'))).toBe(false)
    expect(optionTexts('status').some((text) => text.includes('in progress'))).toBe(true)

    await search('priority', 'urg')
    expect(optionTexts('priority').some((text) => text.includes('low'))).toBe(false)
    expect(optionTexts('priority').some((text) => text.includes('urgent'))).toBe(true)

    await search('repository', 'beta')
    expect(optionTexts('repository').some((text) => text.includes('alpha'))).toBe(false)
    expect(optionTexts('repository').some((text) => text.includes('beta'))).toBe(true)

    await search('executor', 'pi')
    expect(optionTexts('executor').some((text) => text.includes('opencode'))).toBe(false)
    expect(optionTexts('executor').some((text) => text.includes('pi'))).toBe(true)

    await search('model', 'gpt')
    expect(optionTexts('model').some((text) => text.includes('glm'))).toBe(false)
    expect(optionTexts('model').some((text) => text.includes('gpt'))).toBe(true)

    await search('requester', 'grace')
    expect(optionTexts('requester').some((text) => text.includes('ada'))).toBe(false)
    expect(optionTexts('requester').some((text) => text.includes('grace'))).toBe(true)

    await search('deadline', 'over')
    expect(optionTexts('deadline').some((text) => text.includes('due soon'))).toBe(false)
    expect(optionTexts('deadline').some((text) => text.includes('overdue'))).toBe(true)

    await search('state', 'snooz')
    expect(optionTexts('state').some((text) => text.includes('waiting'))).toBe(false)
    expect(optionTexts('state').some((text) => text.includes('snoozed'))).toBe(true)
  })

  it('reorders task columns by dragging a column grip', async () => {
    store.tasks = [
      {
        id: 't1',
        status: 'open',
        priority: 2,
        title: 'One',
        updated_at: '2026-01-01T00:00:00Z',
        next_steps: []
      }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openDisplay(wrapper)

    const popup = wrapper.get('[aria-label="Display options"]')
    const options = popup.findAll('.task-column-option')
    options.forEach((row, index) => {
      row.element.getBoundingClientRect = () => ({
        top: index * 30,
        height: 30,
        bottom: (index + 1) * 30,
        left: 0,
        right: 0,
        width: 0
      })
    })

    const titleOption = options.find((row) => row.text().includes('Title'))
    await titleOption.get('.task-column-grip').trigger('pointerdown', { button: 0 })
    window.dispatchEvent(new MouseEvent('pointermove', { clientY: 5 }))
    await nextTick()
    expect(popup.findAll('.task-column-option')[0].text()).toContain('Title')

    window.dispatchEvent(new MouseEvent('pointerup'))
    await nextTick()
    expect(store.taskColumns.slice(0, 2).map((column) => column.id)).toEqual(['title', 'status'])
    expect(localStorage.getItem('agentic.taskColumns')).toContain('"id":"title"')
    expect(
      wrapper
        .findAll('.task-table thead th')
        .map((th) => th.text())
        .slice(0, 2)
    ).toEqual(['', 'Title'])
  })

  it('shows a generic empty state when a field filter matches nothing and clears it', async () => {
    store.priorityFilter = ['3']
    store.tasks = [{ id: 't1', status: 'open', priority: 0, title: 'Low one', next_steps: [], updated_at: null }]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(wrapper.text()).toContain('No matching tasks')
    await wrapper.get('.panel .btn.ghost').trigger('click')
    expect(store.priorityFilter).toEqual([])
  })

  it('filters by tag, counts the filtered set, and shows tag pills', async () => {
    store.tags = [
      { name: 'bug', count: 1 },
      { name: 'ui', count: 1 }
    ]
    store.tagFilter = ['bug']
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'Bug task', next_steps: [], updated_at: null, tags: ['bug'] },
      { id: 't2', status: 'open', priority: 2, title: 'UI task', next_steps: [], updated_at: null, tags: ['ui'] }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    expect(wrapper.text()).toContain('Bug task')
    expect(wrapper.text()).not.toContain('UI task')
    expect(wrapper.text()).toContain('Open 1')
    const tagRow = wrapper.get('[aria-label="Filter by tag"]')
    expect(tagRow.findAll('.tag-filter')).toHaveLength(3) // All + two tags
    expect(tagRow.find('.tag-filter.active').text()).toContain('bug')
  })

  it('toggles the tag filter from a row pill and clears it', async () => {
    store.tags = [{ name: 'ui', count: 1 }]
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'UI task', next_steps: [], updated_at: null, tags: ['ui'] }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.get('.select-item button.tag-chip').trigger('click')
    expect(store.tagFilter).toEqual(['ui'])
    await openFilters(wrapper)
    await wrapper.get('[aria-label="Filter by tag"] .tag-filter').trigger('click') // "All"
    expect(store.tagFilter).toEqual([])
  })

  it('filters in-flight tasks by linked person and clears it', async () => {
    mocks.peopleList.mockResolvedValue([
      { id: 'p1', name: 'Ada' },
      { id: 'p2', name: 'Grace' },
      { id: 'p3', name: 'Unlinked' }
    ])
    store.tasks = [
      { id: 't1', status: 'open', title: 'Ada task', next_steps: [], updated_at: null, person_ids: ['p1'] },
      { id: 't2', status: 'open', title: 'Grace task', next_steps: [], updated_at: null, person_ids: ['p2'] },
      { id: 't3', status: 'done', title: 'Closed', next_steps: [], updated_at: null, person_ids: ['p1'] }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openFilters(wrapper)

    // Only people linked to an in-flight task get a button, with their count.
    const personRow = wrapper.get('[aria-label="Filter by person"]')
    const names = personRow.findAll('.tag-filter').map((b) => b.text())
    expect(names).toHaveLength(3) // Anyone + two people
    expect(names[1]).toContain('Ada')
    expect(names[2]).toContain('Grace')
    expect(personRow.text()).not.toContain('Unlinked')
    expect(personRow.findAll('.count').map((c) => c.text())).toEqual(['1', '1'])

    await personRow
      .findAll('.tag-filter')
      .find((b) => b.text().includes('Ada'))
      .trigger('click')
    expect(store.personFilter).toEqual(['p1'])
    const rows = wrapper.findAll('.select-item').map((item) => item.text())
    expect(rows.some((text) => text.includes('Ada task'))).toBe(true)
    expect(rows.some((text) => text.includes('Grace task'))).toBe(false)
    expect(wrapper.text()).toContain('Open 1')

    await wrapper.get('[aria-label="Filter by person"] .tag-filter').trigger('click') // "Anyone"
    expect(store.personFilter).toEqual([])
  })

  it('shows each linked person after the task title and filters on click', async () => {
    mocks.peopleList.mockResolvedValue([
      { id: 'p1', name: 'Ada' },
      { id: 'p2', name: 'Grace' }
    ])
    store.tasks = [
      { id: 't1', status: 'open', title: 'Shared task', next_steps: [], updated_at: null, person_ids: ['p1', 'p2'] }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const row = wrapper.get('.select-item')
    const title = row.get('.title')
    // Each linked person renders as a chip, in link order, after the title.
    expect(row.findAll('.person-chip').map((c) => c.text())).toEqual(['Ada', 'Grace'])
    expect(title.element.compareDocumentPosition(row.get('.person-chip').element)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING
    )

    await row.get('.person-chip').trigger('click')
    expect(store.personFilter).toEqual(['p1'])
    expect(row.get('.person-chip').classes()).toContain('active')
  })

  it('shows a person-specific empty state when no task matches the filter', async () => {
    mocks.peopleList.mockResolvedValue([{ id: 'p1', name: 'Ada' }])
    store.personFilter = ['p1']
    store.tasks = [{ id: 't1', status: 'open', title: 'Other', next_steps: [], updated_at: null, person_ids: [] }]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(wrapper.text()).toContain('Nothing linked to "Ada"')
    await wrapper.get('.panel .btn.ghost').trigger('click')
    expect(store.personFilter).toEqual([])
  })

  it('bulk edits the status and tags of selected in-flight tasks', async () => {
    store.tags = [{ name: 'bug', count: 1 }]
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null, tags: [] },
      { id: 't2', status: 'blocked_on_human', priority: 1, title: 'Two', next_steps: [], updated_at: null, tags: [] },
      { id: 't3', status: 'done', priority: 3, title: 'Three', next_steps: [], updated_at: null, tags: [] }
    ]
    mocks.tasksBulkUpdate.mockResolvedValue({ updated: [{ id: 't1' }, { id: 't2' }], missing: [] })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    // The selectable list is the default view; only in-flight tasks show.
    const selectable = wrapper.findAll('.select-item')
    expect(selectable).toHaveLength(2)
    expect(wrapper.text()).not.toContain('Three')

    // The bulk bar stays hidden until at least one task is selected.
    expect(wrapper.find('.bulk-bar').exists()).toBe(false)

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    expect(wrapper.find('.bulk-bar').exists()).toBe(true)
    await wrapper.find('input[aria-label="Select every shown task"]').setValue(true)
    expect(wrapper.text()).toContain('2 selected')

    await wrapper.get('.bulk-bar .bulk-status .ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Done'))
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Apply')
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksBulkUpdate).toHaveBeenCalledWith({ ids: ['t1', 't2'], status: 'done' })
    expect(store.loadTasks).toHaveBeenCalled()
    expect(store.toast).toEqual({ message: 'Updated 2 tasks', isError: false })
  })

  it('bulk edits the priority of selected in-flight tasks', async () => {
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null },
      { id: 't2', status: 'blocked_on_human', priority: 1, title: 'Two', next_steps: [], updated_at: null }
    ]
    mocks.tasksBulkUpdate.mockResolvedValue({ updated: [{ id: 't1' }, { id: 't2' }], missing: [] })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper.find('input[aria-label="Select every shown task"]').setValue(true)

    await wrapper.get('.bulk-bar .bulk-priority .ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Urgent'))
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Apply')
      .trigger('click')
    await flushPromises()

    // Priority 0 is a real value, so a chosen 0 must still be sent.
    expect(mocks.tasksBulkUpdate).toHaveBeenCalledWith({ ids: ['t1', 't2'], priority: 3 })
    expect(store.toast).toEqual({ message: 'Updated 2 tasks', isError: false })
  })

  it('bulk sends priority 0 when low is chosen', async () => {
    store.tasks = [{ id: 't1', status: 'open', priority: 3, title: 'One', next_steps: [], updated_at: null }]
    mocks.tasksBulkUpdate.mockResolvedValue({ updated: [{ id: 't1' }], missing: [] })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper.get('.bulk-bar .bulk-priority .ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Low'))
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Apply')
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksBulkUpdate).toHaveBeenCalledWith({ ids: ['t1'], priority: 0 })
  })

  it('bulk sets the project of selected in-flight tasks', async () => {
    store.projects = [
      { id: 'p1', name: 'Alpha', task_statuses: [] },
      { id: 'p2', name: 'Beta', task_statuses: [] }
    ]
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'One', project_id: 'p1', next_steps: [], updated_at: null }
    ]
    mocks.tasksBulkUpdate.mockResolvedValue({ updated: [{ id: 't1' }], missing: [] })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper.get('.bulk-bar .bulk-project .ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Beta'))
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Apply')
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksBulkUpdate).toHaveBeenCalledWith({ ids: ['t1'], project_id: 'p2' })
    expect(store.toast).toEqual({ message: 'Updated 1 task', isError: false })
  })

  it('deletes the selected tasks after confirmation', async () => {
    vi.stubGlobal(
      'confirm',
      vi.fn(() => true)
    )
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null },
      { id: 't2', status: 'blocked_on_human', priority: 1, title: 'Two', next_steps: [], updated_at: null }
    ]
    mocks.tasksBulkRemove.mockResolvedValue({ deleted: ['t1', 't2'], missing: [] })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper.find('input[aria-label="Select every shown task"]').setValue(true)
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete')
      .trigger('click')
    await flushPromises()

    expect(global.confirm).toHaveBeenCalledWith('Delete 2 selected tasks? This cannot be undone.')
    expect(mocks.tasksBulkRemove).toHaveBeenCalledWith(['t1', 't2'])
    expect(store.loadTasks).toHaveBeenCalled()
    expect(store.toast).toEqual({ message: 'Deleted 2 tasks', isError: false })
    expect(wrapper.find('.bulk-bar').exists()).toBe(false)
  })

  it('keeps the selection when the delete confirmation is declined', async () => {
    vi.stubGlobal(
      'confirm',
      vi.fn(() => false)
    )
    store.tasks = [{ id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null }]

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete')
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksBulkRemove).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('1 selected')
  })

  it('changes a task status inline from its row, like the sidebar', async () => {
    store.tasks = [{ id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null }]
    mocks.tasksUpdate.mockResolvedValue({ id: 't1', status: 'blocked_on_human' })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    // The row shows an icon-only status picker, not a read-only icon.
    const select = wrapper.get('.select-item .task-status-select')
    await select.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Blocked on human'))
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { status: 'blocked_on_human' })
    expect(store.tasks[0].status).toBe('blocked_on_human')
  })

  it('reverts a row status when the update fails', async () => {
    store.tasks = [{ id: 't1', status: 'open', priority: 2, title: 'One', next_steps: [], updated_at: null }]
    mocks.tasksUpdate.mockRejectedValue(new Error('offline'))

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const select = wrapper.get('.select-item .task-status-select')
    await select.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Blocked on human'))
      .trigger('click')
    await flushPromises()

    expect(store.tasks[0].status).toBe('open')
    expect(store.toast).toEqual({ message: 'offline', isError: true })
  })

  it('shows each task priority as an icon in its row', async () => {
    store.tasks = [
      { id: 't1', status: 'open', priority: 3, title: 'Urgent one', next_steps: [], updated_at: null },
      { id: 't2', status: 'open', priority: 0, title: 'Low one', next_steps: [], updated_at: null }
    ]

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const icons = wrapper.findAll('.select-item .task-priority')
    expect(icons).toHaveLength(2)
    expect(icons[0].classes()).toContain('prio-urgent')
    expect(icons[1].classes()).toContain('prio-low')
    expect(icons[0].attributes('title')).toBe('Priority: urgent')
  })

  it('changes a task priority inline from the circle in its row', async () => {
    store.tasks = [{ id: 't1', status: 'open', priority: 3, title: 'One', next_steps: [], updated_at: null }]
    mocks.tasksUpdate.mockResolvedValue({ id: 't1', priority: 0 })

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const select = wrapper.get('.select-item .task-priority-select')
    await select.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Low'))
      .trigger('click')
    await flushPromises()

    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { priority: 0 })
    expect(store.tasks[0].priority).toBe(0)
  })

  it('reverts a row priority when the update fails', async () => {
    store.tasks = [{ id: 't1', status: 'open', priority: 3, title: 'One', next_steps: [], updated_at: null }]
    mocks.tasksUpdate.mockRejectedValue(new Error('offline'))

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const select = wrapper.get('.select-item .task-priority-select')
    await select.get('.ss-trigger').trigger('click')
    await wrapper
      .findAll('.ss-option')
      .find((o) => o.text().includes('Low'))
      .trigger('click')
    await flushPromises()

    expect(store.tasks[0].priority).toBe(3)
    expect(store.toast).toEqual({ message: 'offline', isError: true })
  })

  it('shows an upcoming deadlines section for near, in-flight deadlines only', async () => {
    const soon = new Date(Date.now() + 3_600_000).toISOString()
    const far = new Date(Date.now() + 20 * 86_400_000).toISOString()
    store.tasks = [
      { id: 't1', status: 'open', priority: 2, title: 'DueSoon', deadline: soon, next_steps: [], updated_at: null },
      { id: 't2', status: 'open', priority: 2, title: 'DueLater', deadline: far, next_steps: [], updated_at: null },
      { id: 't3', status: 'done', priority: 2, title: 'Closed', deadline: soon, next_steps: [], updated_at: null }
    ]

    const wrapper = mount(TasksView, stub)
    await flushPromises()

    const section = wrapper.get('.deadline-panel')
    expect(section.text()).toContain('Upcoming deadlines')
    expect(section.text()).toContain('DueSoon')
    expect(section.text()).not.toContain('DueLater')
    expect(section.text()).not.toContain('Closed')

    // The window control narrows and widens the section.
    await section.get('select').setValue(30)
    await flushPromises()
    expect(wrapper.get('.deadline-panel').text()).toContain('DueLater')
  })

  it("groups the list by the task's main repository and returns to the flat list", async () => {
    store.repositories = [
      { id: 'r1', name: 'alpha' },
      { id: 'r2', name: 'beta' }
    ]
    store.tasks = [
      { id: 't1', status: 'open', title: 'Alpha task', repository_ids: ['r1', 'r2'], next_steps: [], updated_at: null },
      { id: 't2', status: 'open', title: 'Beta task', repository_ids: ['r2'], next_steps: [], updated_at: null },
      { id: 't3', status: 'open', title: 'Loose task', repository_ids: [], next_steps: [], updated_at: null }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    // The default is one flat table with no group headings.
    expect(wrapper.findAll('.task-table')).toHaveLength(1)
    expect(wrapper.find('.task-group-head').exists()).toBe(false)

    await openDisplay(wrapper)
    await wrapper.get('.group-select').setValue('repository')
    expect(store.groupBy).toBe('repository')
    // The choice is remembered per device.
    expect(localStorage.getItem('agentic.taskGroup')).toBe('repository')

    // Grouping keeps one table and adds a spanning heading row per group.
    expect(wrapper.findAll('.task-table')).toHaveLength(1)
    const groups = wrapper.findAll('.task-table tbody').map((body) => ({
      head: body.get('.task-group-name').text(),
      count: body.get('.task-group-count').text(),
      titles: body.findAll('.title').map((t) => t.text())
    }))
    // alpha leads with r2 on Alpha task, so it groups under beta, not alpha.
    expect(groups).toEqual([
      { head: 'alpha', count: '1', titles: ['Alpha task'] },
      { head: 'beta', count: '1', titles: ['Beta task'] },
      { head: 'No repository', count: '1', titles: ['Loose task'] }
    ])

    // Choosing None again collapses back to the flat table.
    await wrapper.get('.group-select').setValue('')
    expect(wrapper.findAll('.task-table')).toHaveLength(1)
    expect(wrapper.findAll('.task-group-head')).toHaveLength(0)
    expect(wrapper.findAll('.select-item')).toHaveLength(3)
  })

  it('sub groups inside each group in the same table', async () => {
    store.groupBy = 'status'
    store.tasks = [
      { id: 't1', status: 'open', priority: 3, title: 'Open urgent', next_steps: [], updated_at: null },
      { id: 't2', status: 'open', priority: 1, title: 'Open medium', next_steps: [], updated_at: null },
      { id: 't3', status: 'in_progress', priority: 3, title: 'Doing urgent', next_steps: [], updated_at: null },
      { id: 't4', status: 'in_progress', priority: 0, title: 'Doing low', next_steps: [], updated_at: null }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    await openDisplay(wrapper)

    const subSelect = wrapper.get('select[aria-label="Sub group tasks by"]')
    expect(
      subSelect
        .findAll('option')
        .find((option) => option.text() === 'Status')
        .attributes('disabled')
    ).toBeDefined()
    await subSelect.setValue('priority')
    expect(store.subGroupBy).toBe('priority')
    expect(localStorage.getItem('agentic.taskSubGroup')).toBe('priority')

    expect(wrapper.findAll('.task-table')).toHaveLength(1)
    expect(wrapper.findAll('.task-group-name').map((h) => h.text())).toEqual(['Open', 'In progress'])
    expect(wrapper.findAll('.task-subgroup-name').map((h) => h.text())).toEqual(['Urgent', 'Medium', 'Urgent', 'Low'])
    expect(wrapper.findAll('.select-item .title').map((t) => t.text())).toEqual([
      'Open urgent',
      'Open medium',
      'Doing urgent',
      'Doing low'
    ])

    // Picking the sub-grouped field as the primary group clears the duplicate.
    await wrapper.get('select[aria-label="Group tasks by"]').setValue('priority')
    expect(store.groupBy).toBe('priority')
    expect(store.subGroupBy).toBe('')
    expect(wrapper.findAll('.task-subgroup-head')).toHaveLength(0)
  })

  it('keeps every shown task selectable while grouped', async () => {
    store.groupBy = 'status'
    store.tasks = [
      { id: 't1', status: 'open', title: 'One', next_steps: [], updated_at: null },
      { id: 't2', status: 'blocked_on_human', title: 'Two', next_steps: [], updated_at: null }
    ]
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(wrapper.findAll('.task-table')).toHaveLength(1)
    expect(wrapper.findAll('.task-group-name').map((h) => h.text())).toEqual(['Open', 'Blocked on human'])

    await wrapper.findAll('.select-item .row-check')[0].setValue(true)
    await wrapper.find('input[aria-label="Select every shown task"]').setValue(true)
    expect(wrapper.text()).toContain('2 selected')
  })

  it('loads a named view from the URL, applies its settings, and returns to All tasks', async () => {
    store.tasks = [
      { id: 't1', status: 'open', title: 'Open Alpha', next_steps: [], updated_at: null },
      { id: 't2', status: 'done', title: 'Done Beta', next_steps: [], updated_at: null }
    ]
    store.taskViews = [
      {
        id: 'v1',
        name: 'Finished work',
        config: normalizeTaskViewConfig({
          filters: { search: 'Beta', statuses: ['done'] },
          group_by: 'project',
          sort_by: 'title',
          sort_dir: 'asc',
          columns: [{ id: 'title', visible: true }],
          deadline_window: 14
        })
      }
    ]
    route.query = { view: 'v1' }
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    expect(store.activeTaskViewId).toBe('v1')
    expect(store.searchFilter).toBe('Beta')
    expect(store.statusFilter).toEqual(['done'])
    expect(store.groupBy).toBe('project')
    expect(store.taskSortBy).toBe('title')
    expect(store.taskSortDir).toBe('asc')
    expect(store.taskColumns[0]).toEqual({ id: 'title', visible: true })
    expect(store.deadlineWindow).toBe(14)
    expect(wrapper.get('.task-views-tabs button.active').text()).toBe('Finished work')
    expect(wrapper.findAll('.select-item .title').map((node) => node.text())).toEqual(['Done Beta'])

    await wrapper
      .findAll('.task-views-tabs button')
      .find((button) => button.text() === 'All tasks')
      .trigger('click')
    await flushPromises()
    expect(store.activeTaskViewId).toBe('')
    expect(store.searchFilter).toBe('')
    expect(store.statusFilter).toEqual([])
    expect(store.groupBy).toBe('')
    expect(store.deadlineWindow).toBe(7)
    expect(mocks.replace).toHaveBeenCalledWith({ path: '/', query: {} })
  })

  it('edits a named view without overwriting the device default preferences', async () => {
    store.tasks = [{ id: 't1', status: 'open', title: 'One', next_steps: [], updated_at: null }]
    store.taskViews = [
      {
        id: 'v1',
        name: 'Compact',
        config: normalizeTaskViewConfig({
          columns: [{ id: 'title', visible: true }]
        })
      }
    ]
    store.groupBy = 'project'
    localStorage.setItem('agentic.taskGroup', 'project')
    route.query = { view: 'v1' }
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    expect(store.groupBy).toBe('')
    await openDisplay(wrapper)
    const popup = wrapper.get('[aria-label="Display options"]')
    const tagsOption = popup.findAll('.task-column-option').find((row) => row.text().includes('Tags'))
    await tagsOption.get('input[type="checkbox"]').setValue(false)
    expect(store.taskColumns.find((column) => column.id === 'tags').visible).toBe(false)
    expect(localStorage.getItem('agentic.taskColumns')).toBeNull()
    expect(localStorage.getItem('agentic.taskGroup')).toBe('project')
    expect(wrapper.find('.task-view-dirty').exists()).toBe(true)

    await wrapper
      .findAll('.task-views-tabs button')
      .find((button) => button.text() === 'All tasks')
      .trigger('click')
    await flushPromises()
    expect(store.taskColumns.find((column) => column.id === 'tags').visible).toBe(true)
    expect(store.groupBy).toBe('project')
  })

  it('falls back to All tasks when the URL names a missing view', async () => {
    route.query = { view: 'gone' }
    const wrapper = mount(TasksView, stub)
    await flushPromises()
    expect(store.activeTaskViewId).toBe('')
    expect(wrapper.get('.task-views-tabs button.active').text()).toBe('All tasks')
    expect(mocks.replace).toHaveBeenCalledWith({ path: '/', query: {} })
  })

  it('creates a view from the current settings, saves, reverts, renames, and deletes it', async () => {
    store.tasks = [{ id: 't1', status: 'open', title: 'One', next_steps: [], updated_at: null }]
    mocks.taskViewsCreate.mockImplementation(async (body) => ({
      id: 'v9',
      name: body.name,
      config: body.config
    }))
    mocks.taskViewsUpdate.mockImplementation(async (id, body) => {
      const current = store.taskViews.find((view) => view.id === id)
      return {
        ...current,
        ...(body.name !== undefined ? { name: body.name } : {}),
        ...(body.config ? { config: body.config } : {})
      }
    })
    mocks.taskViewsRemove.mockResolvedValue()
    vi.stubGlobal('confirm', () => true)
    const wrapper = mount(TasksView, stub)
    await flushPromises()

    store.searchFilter = 'fix'
    store.priorityFilter = ['3']
    await nextTick()
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save as view')
      .trigger('click')
    await wrapper.get('input[aria-label="View name"]').setValue('Urgent fixes')
    await wrapper.get('.task-view-form').trigger('submit')
    await flushPromises()

    expect(mocks.taskViewsCreate).toHaveBeenCalledTimes(1)
    const createBody = mocks.taskViewsCreate.mock.calls[0][0]
    expect(createBody.name).toBe('Urgent fixes')
    expect(createBody.config.filters.search).toBe('fix')
    expect(createBody.config.filters.priorities).toEqual(['3'])
    expect(store.activeTaskViewId).toBe('v9')
    expect(mocks.replace).toHaveBeenCalledWith({ path: '/', query: { view: 'v9' } })
    expect(wrapper.get('.task-views-tabs button.active').text()).toBe('Urgent fixes')

    store.searchFilter = 'fix crash'
    await nextTick()
    expect(wrapper.find('.task-view-dirty').exists()).toBe(true)
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save')
      .trigger('click')
    await flushPromises()
    expect(mocks.taskViewsUpdate).toHaveBeenCalledWith('v9', {
      config: expect.objectContaining({
        filters: expect.objectContaining({ search: 'fix crash' })
      })
    })
    expect(wrapper.find('.task-view-dirty').exists()).toBe(false)

    store.searchFilter = 'something else'
    await nextTick()
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Revert')
      .trigger('click')
    expect(store.searchFilter).toBe('fix crash')
    expect(wrapper.find('.task-view-dirty').exists()).toBe(false)

    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Rename')
      .trigger('click')
    await wrapper.get('input[aria-label="View name"]').setValue('Renamed view')
    await wrapper.get('.task-view-form').trigger('submit')
    await flushPromises()
    expect(mocks.taskViewsUpdate).toHaveBeenCalledWith('v9', { name: 'Renamed view' })
    expect(wrapper.get('.task-views-tabs button.active').text()).toBe('Renamed view')

    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Delete view')
      .trigger('click')
    await flushPromises()
    expect(mocks.taskViewsRemove).toHaveBeenCalledWith('v9')
    expect(store.activeTaskViewId).toBe('')
    expect(store.taskViews).toEqual([])
    expect(wrapper.get('.task-views-tabs button.active').text()).toBe('All tasks')
    expect(mocks.replace).toHaveBeenLastCalledWith({ path: '/', query: {} })
  })
})
