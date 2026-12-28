import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  routeQuery: {},
  replace: vi.fn(),
  routerPush: vi.fn(),
  harnessesFull: vi.fn(),
  harnessesList: vi.fn(),
  harnessesCreate: vi.fn(),
  harnessesUpdate: vi.fn(),
  harnessesModels: vi.fn(),
  settingsGet: vi.fn(),
  settingsUpdate: vi.fn(),
  settingsPreviewPolicy: vi.fn(),
  settingsRefreshStatus: vi.fn(),
  repositoriesCreate: vi.fn(),
  repositoriesCreateBulk: vi.fn(),
  repositoriesRemove: vi.fn(),
  itemsRefresh: vi.fn(),
  itemsRefreshSource: vi.fn(),
  githubRepository: vi.fn(),
  githubCreateIssue: vi.fn(),
  tasksCreate: vi.fn(),
  changesList: vi.fn(),
  changesCreate: vi.fn(),
  tasksGet: vi.fn(),
  tasksUpdate: vi.fn(),
  tasksRemove: vi.fn(),
  tasksAssociate: vi.fn(),
  reviewsTask: vi.fn(),
  reviewsReport: vi.fn(),
  openTaskStream: vi.fn()
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: mocks.routeQuery }),
  useRouter: () => ({ replace: mocks.replace, push: mocks.routerPush })
}))

vi.mock('../api', () => ({
  api: {
    harnesses: {
      full: mocks.harnessesFull,
      list: mocks.harnessesList,
      create: mocks.harnessesCreate,
      update: mocks.harnessesUpdate,
      models: mocks.harnessesModels
    },
    settings: {
      get: mocks.settingsGet,
      update: mocks.settingsUpdate,
      previewRefreshPolicy: mocks.settingsPreviewPolicy,
      refreshStatus: mocks.settingsRefreshStatus
    },
    repositories: {
      create: mocks.repositoriesCreate,
      createBulk: mocks.repositoriesCreateBulk,
      remove: mocks.repositoriesRemove
    },
    items: { refresh: mocks.itemsRefresh, refreshSource: mocks.itemsRefreshSource },
    github: { repository: mocks.githubRepository, createIssue: mocks.githubCreateIssue },
    changes: { list: mocks.changesList, create: mocks.changesCreate },
    tasks: {
      get: mocks.tasksGet,
      update: mocks.tasksUpdate,
      remove: mocks.tasksRemove,
      create: mocks.tasksCreate,
      associate: mocks.tasksAssociate
    },
    reviews: { task: mocks.reviewsTask, report: mocks.reviewsReport }
  },
  openTaskStream: mocks.openTaskStream
}))

import TaskView from '../views/TaskView.vue'
import { store } from '../store'

const RouterLinkStub = { props: ['to'], template: '<a><slot /></a>' }

beforeEach(() => {
  vi.clearAllMocks()
  store.toast = null
  store.harnesses = []
  store.repositories = []
  store.people = []
  store.projects = []
  mocks.changesList.mockResolvedValue([])
  mocks.githubRepository.mockResolvedValue({ items: [], failed: [] })
  mocks.harnessesModels.mockResolvedValue({ models: [] })
  mocks.routeQuery = {}
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('TaskView', () => {
  const task = {
    id: 't1',
    title: 'My task',
    description: 'desc',
    status: 'open',
    priority: 2,
    repository_ids: [],
    timeline: [],
    runs: []
  }

  const EditableStub = {
    props: ['value', 'placeholder'],
    emits: ['save'],
    template: '<div class="et" @click="$emit(\'save\', \'NEW\')"></div>'
  }
  const passthrough = { template: '<div class="stub"><slot /></div>' }
  // Renders the labels of the links it is handed, so the header's choice of the
  // newest link set can be asserted.
  const SessionLinksStub = {
    name: 'SessionLinks',
    props: ['links', 'compact'],
    template: '<div class="sl">{{ (links || []).map((l) => l.label).join(",") }}</div>'
  }

  const stubs = {
    RouterLink: RouterLinkStub,
    EditableText: EditableStub,
    SearchSelect: passthrough,
    RepositorySelect: passthrough,
    PeopleSelect: passthrough,
    StatusIcon: passthrough,
    PriorityIcon: passthrough,
    ContextPanel: passthrough,
    NotesPanel: passthrough,
    AgentPanel: passthrough,
    SessionsPanel: passthrough,
    ItemsPanel: { template: '<div class="items-panel" />' },
    WorktreesPanel: { template: '<div class="worktrees-panel" />' },
    ChangesPanel: { template: '<div class="changes-panel" />' },
    DependenciesSelect: passthrough,
    TimelinePanel: { template: '<div class="timeline-panel" />' },
    SessionLinks: SessionLinksStub,
    TaskReviewPanel: { template: '<div class="task-review-stub" />' },
    TaskIssuePanel: { template: '<div class="task-issue-stub" />' }
  }

  beforeEach(() => {
    mocks.tasksGet.mockResolvedValue(task)
    mocks.openTaskStream.mockReturnValue(vi.fn())
    vi.spyOn(store, 'loadHarnesses').mockResolvedValue()
    vi.spyOn(store, 'loadRepositories').mockResolvedValue()
  })

  const mountView = () => mount(TaskView, { props: { id: 't1' }, global: { stubs } })

  it('loads the task and subscribes to its stream', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(mocks.tasksGet).toHaveBeenCalledWith('t1')
    expect(mocks.openTaskStream).toHaveBeenCalledWith('t1', expect.any(Function))
    expect(wrapper.find('.et').exists()).toBe(true)
  })

  it('shows a not-found state when the load fails', async () => {
    mocks.tasksGet.mockRejectedValue(new Error('404'))
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.text()).toContain('Task not found')
  })

  it('reloads when the task stream reports a change', async () => {
    let onEvent
    mocks.openTaskStream.mockImplementation((id, cb) => {
      onEvent = cb
      return vi.fn()
    })
    mountView()
    await flushPromises()
    expect(mocks.tasksGet).toHaveBeenCalledTimes(1)

    onEvent({ kind: 'task', action: 'updated' })
    await flushPromises()
    expect(mocks.tasksGet).toHaveBeenCalledTimes(2)
  })

  it('saves an edited field', async () => {
    mocks.tasksUpdate.mockResolvedValue({})
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('.et').trigger('click')
    await flushPromises()
    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { title: 'NEW' })
    expect(wrapper.emitted('changed')).toBeTruthy()
  })

  it('shows a recorded session link in the header', async () => {
    mocks.tasksGet.mockResolvedValue({
      ...task,
      sessions: [
        {
          id: 's1',
          session_id: 'ses_1',
          created_at: '2026-02-01T00:00:00Z',
          links: [{ id: 'openchamber', label: 'Open in OpenChamber', url: 'http://oc/?session=ses_1' }]
        }
      ]
    })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.get('.sl').text()).toBe('Open in OpenChamber')
  })

  it('shows the newest link set across runs and sessions', async () => {
    mocks.tasksGet.mockResolvedValue({
      ...task,
      runs: [{ id: 'r1', created_at: '2026-01-01T00:00:00Z', links: [{ id: 'command', label: 'Resume command' }] }],
      sessions: [
        {
          id: 's1',
          session_id: 'ses_1',
          created_at: '2026-02-01T00:00:00Z',
          links: [{ id: 'openchamber', label: 'Open in OpenChamber', url: 'u' }]
        }
      ]
    })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.get('.sl').text()).toBe('Open in OpenChamber')
  })

  const ALL_PROPERTY_LABELS = [
    'Status',
    'Priority',
    'Project',
    'Executor',
    'Model',
    'Deadline',
    'Waiting on',
    'Snooze',
    'Tags',
    'People',
    'Requested by',
    'Repositories'
  ]

  it('renders every property under its own label', async () => {
    const wrapper = mountView()
    await flushPromises()
    const labels = wrapper.findAll('.properties .prop-label').map((label) => label.text())
    expect(labels).toEqual(ALL_PROPERTY_LABELS)
    expect(wrapper.find('.properties-toggle').exists()).toBe(false)
  })

  it('shows only the set properties on a phone and reveals the rest on tap', async () => {
    const original = window.innerWidth
    try {
      window.innerWidth = 375
      mocks.tasksGet.mockResolvedValue({ ...task, project_id: 'p1', tags: ['urgent'], repository_ids: ['r1'] })
      const wrapper = mountView()
      await flushPromises()
      const labels = () => wrapper.findAll('.properties .prop-label').map((label) => label.text())
      expect(labels()).toEqual(['Status', 'Priority', 'Project', 'Tags', 'Repositories'])

      const toggle = wrapper.get('.properties-toggle')
      expect(toggle.attributes('aria-expanded')).toBe('false')
      expect(toggle.text()).toContain('Show all')

      await toggle.trigger('click')
      expect(labels()).toEqual(ALL_PROPERTY_LABELS)
      expect(wrapper.get('.properties-toggle').attributes('aria-expanded')).toBe('true')
      expect(wrapper.get('.properties-toggle').text()).toContain('Show fewer')

      await wrapper.get('.properties-toggle').trigger('click')
      expect(labels()).toEqual(['Status', 'Priority', 'Project', 'Tags', 'Repositories'])
    } finally {
      window.innerWidth = original
    }
  })

  it('updates the property list when the viewport crosses the phone breakpoint', async () => {
    const original = window.innerWidth
    try {
      window.innerWidth = 375
      const wrapper = mountView()
      await flushPromises()
      expect(wrapper.findAll('.properties .prop-label').map((label) => label.text())).toEqual(['Status', 'Priority'])

      window.innerWidth = 1024
      window.dispatchEvent(new Event('resize'))
      await flushPromises()
      expect(wrapper.find('.properties-toggle').exists()).toBe(false)
      expect(wrapper.findAll('.properties .prop-label').map((label) => label.text())).toEqual(ALL_PROPERTY_LABELS)

      window.innerWidth = 375
      window.dispatchEvent(new Event('resize'))
      await flushPromises()
      expect(wrapper.findAll('.properties .prop-label').map((label) => label.text())).toEqual(['Status', 'Priority'])
    } finally {
      window.innerWidth = original
    }
  })

  it('shows the linked tasks property on a phone when the task has links', async () => {
    const original = window.innerWidth
    try {
      window.innerWidth = 375
      const DepStub = {
        name: 'DependenciesSelect',
        emits: ['changed', 'links'],
        template: '<div class="dep-stub" />'
      }
      const wrapper = mount(TaskView, {
        props: { id: 't1' },
        global: { stubs: { ...stubs, DependenciesSelect: DepStub } }
      })
      await flushPromises()
      const dep = wrapper.findComponent({ name: 'DependenciesSelect' })
      expect(wrapper.get('.dep-stub').element.style.display).toBe('none')

      dep.vm.$emit('links', true)
      await flushPromises()
      expect(wrapper.get('.dep-stub').element.style.display).not.toBe('none')

      // Expand, then collapse again: the links property stays visible.
      await wrapper.get('.properties-toggle').trigger('click')
      await wrapper.get('.properties-toggle').trigger('click')
      expect(wrapper.get('.dep-stub').element.style.display).not.toBe('none')
    } finally {
      window.innerWidth = original
    }
  })

  it('hides the properties toggle on a phone once every property is set', async () => {
    const original = window.innerWidth
    try {
      window.innerWidth = 375
      mocks.tasksGet.mockResolvedValue({
        ...task,
        project_id: 'p1',
        harness_id: 'h1',
        model: 'm1',
        deadline: '2026-12-30T12:00:00Z',
        waiting_on_person_id: 'p1',
        waiting_on_name: 'Ada',
        snoozed_until: '2026-12-29T12:00:00Z',
        tags: ['urgent'],
        people: [{ id: 'p1', name: 'Ada' }],
        requesters: [{ id: 'p2', name: 'Grace' }],
        repository_ids: ['r1']
      })
      const DepStub = {
        name: 'DependenciesSelect',
        emits: ['changed', 'links'],
        template: '<div class="dep-stub" />'
      }
      const wrapper = mount(TaskView, {
        props: { id: 't1' },
        global: { stubs: { ...stubs, DependenciesSelect: DepStub } }
      })
      await flushPromises()
      expect(wrapper.find('.properties-toggle').exists()).toBe(true)

      wrapper.findComponent({ name: 'DependenciesSelect' }).vm.$emit('links', true)
      await flushPromises()
      expect(wrapper.find('.properties-toggle').exists()).toBe(false)
      expect(wrapper.findAll('.properties .prop-label').map((label) => label.text())).toEqual(ALL_PROPERTY_LABELS)
    } finally {
      window.innerWidth = original
    }
  })

  it('clears an inherited task model to null', async () => {
    store.harnesses = [{ id: 'h1', name: 'opencode' }]
    store.projects = [{ id: 'p1', name: 'Atlas', harness_id: 'h1', model: 'project/model' }]
    mocks.tasksGet.mockResolvedValue({
      ...task,
      project_id: 'p1',
      project_name: 'Atlas',
      harness_id: null,
      model: null,
      effective_harness_id: 'h1',
      effective_model: 'project/model'
    })
    mocks.harnessesModels.mockResolvedValue({ models: [{ value: 'project/model', name: 'Project model' }] })
    mocks.tasksUpdate.mockResolvedValue({})
    const wrapper = mountView()
    await flushPromises()
    expect(mocks.harnessesModels).toHaveBeenCalledWith('h1')
    expect(wrapper.getComponent('.model-select').props('emptyLabel')).toContain('project/model')
    await wrapper.getComponent('.model-select').vm.$emit('update:modelValue', '')
    await flushPromises()
    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { model: null })
  })

  it('saves the chosen executor and model and loads the executor models', async () => {
    store.harnesses = [{ id: 'h1', name: 'opencode' }]
    mocks.tasksGet.mockResolvedValue({ ...task, harness_id: 'h1', model: 'zai/glm' })
    mocks.harnessesModels.mockResolvedValue({
      models: [
        { value: 'zai/glm', name: 'GLM' },
        { value: 'other/model', name: 'Other' }
      ]
    })
    mocks.tasksUpdate.mockResolvedValue({})
    const wrapper = mountView()
    await flushPromises()
    expect(mocks.harnessesModels).toHaveBeenCalledWith('h1')

    const props = wrapper.getComponent('.executor-select').props('modelValue')
    expect(props).toBe('h1')
    await wrapper.getComponent('.model-select').vm.$emit('update:modelValue', 'other/model')
    await flushPromises()
    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { model: 'other/model' })
  })

  it('puts the description and its context side by side above the panels in the main column', async () => {
    const wrapper = mount(TaskView, {
      props: { id: 't1' },
      global: {
        stubs: {
          ...stubs,
          ContextPanel: { template: '<section class="context" />' },
          ChecklistPanel: { template: '<section class="checklist" />' },
          NotesPanel: { template: '<section class="notes" />' }
        }
      }
    })
    await flushPromises()
    const band = wrapper.get('.grid-even')
    expect(band.element.children).toHaveLength(2)
    expect(band.findAll('.et')).toHaveLength(1)
    expect(band.get('.context').exists()).toBe(true)
    // Checklist opens the panels below the band in the main column, then notes.
    const main = wrapper.get('.task-main').element
    const checklist = wrapper.get('.checklist').element
    const notes = wrapper.get('.notes').element
    expect(main.firstElementChild).toBe(band.element)
    expect(band.element.nextElementSibling).toBe(checklist)
    expect(checklist.nextElementSibling).toBe(notes)
  })

  it('puts the properties in a right sidebar beside the main content', async () => {
    const wrapper = mountView()
    await flushPromises()
    const properties = wrapper.get('.properties').element
    const sidebar = wrapper.get('.task-sidebar').element
    const main = wrapper.get('.task-main').element
    expect(sidebar.contains(properties)).toBe(true)
    expect(main.contains(properties)).toBe(false)
    expect(main.firstElementChild).toBe(wrapper.get('.grid-even').element)
  })

  it('orders worktrees, items, and changes before the timeline in the main column', async () => {
    const wrapper = mountView()
    await flushPromises()
    const main = [...wrapper.get('.task-main').element.children]
    const indexOf = (selector) => main.indexOf(wrapper.get(selector).element)
    expect(indexOf('.worktrees-panel')).toBeLessThan(indexOf('.items-panel'))
    expect(indexOf('.items-panel')).toBeLessThan(indexOf('.changes-panel'))
    expect(indexOf('.changes-panel')).toBeLessThan(indexOf('.timeline-panel'))
  })

  const prAssoc = {
    id: 'a1',
    item: {
      id: 'i1',
      source: 'github',
      kind: 'pull_request',
      url: 'https://github.com/acme/api/pull/42',
      metadata_json: {}
    }
  }
  const issueAssoc = {
    id: 'a2',
    item: {
      id: 'i2',
      source: 'github',
      kind: 'issue',
      url: 'https://github.com/acme/api/issues/7',
      metadata_json: {}
    }
  }
  const viewButton = (wrapper, label) => wrapper.findAll('.view-switch-btn').find((button) => button.text() === label)

  it('orders the mode switch Default, Issue, PR', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.findAll('.view-switch-btn').map((button) => button.text())).toEqual(['Default', 'Issue', 'PR'])
  })

  it('offers PR mode only when the task links a pull request', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(viewButton(wrapper, 'PR').attributes('disabled')).toBeDefined()

    mocks.tasksGet.mockResolvedValue({ ...task, associations: [prAssoc] })
    const linked = mountView()
    await flushPromises()
    expect(viewButton(linked, 'PR').attributes('disabled')).toBeUndefined()
  })

  it('switches between the default view and PR mode', async () => {
    mocks.tasksGet.mockResolvedValue({ ...task, associations: [prAssoc] })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(false)
    expect(wrapper.find('.properties').exists()).toBe(true)

    await viewButton(wrapper, 'PR').trigger('click')
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(true)
    expect(wrapper.find('.properties').exists()).toBe(false)

    await viewButton(wrapper, 'Default').trigger('click')
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(false)
    expect(wrapper.find('.properties').exists()).toBe(true)
  })

  it('falls back to the default view when the last linked pull request goes away', async () => {
    let onEvent
    mocks.openTaskStream.mockImplementation((id, cb) => {
      onEvent = cb
      return vi.fn()
    })
    mocks.tasksGet.mockResolvedValue({ ...task, associations: [prAssoc] })
    const wrapper = mountView()
    await flushPromises()
    await viewButton(wrapper, 'PR').trigger('click')
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(true)

    mocks.tasksGet.mockResolvedValue({ ...task, associations: [] })
    onEvent({ kind: 'task', action: 'items_changed' })
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(false)
    expect(wrapper.find('.properties').exists()).toBe(true)
  })

  it('opens in PR mode from the URL query', async () => {
    mocks.routeQuery = { view: 'pr' }
    mocks.tasksGet.mockResolvedValue({ ...task, associations: [prAssoc] })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(true)
  })

  it('ignores a PR-mode query when the task links no pull request', async () => {
    mocks.routeQuery = { view: 'pr' }
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('.task-review-stub').exists()).toBe(false)
    expect(wrapper.find('.properties').exists()).toBe(true)
  })

  it('records the view mode in the URL', async () => {
    mocks.tasksGet.mockResolvedValue({ ...task, associations: [prAssoc] })
    const wrapper = mountView()
    await flushPromises()

    await viewButton(wrapper, 'PR').trigger('click')
    await flushPromises()
    expect(mocks.replace).toHaveBeenCalledWith({ query: { view: 'pr' } })

    await viewButton(wrapper, 'Default').trigger('click')
    await flushPromises()
    expect(mocks.replace).toHaveBeenLastCalledWith({ query: {} })
  })

  it('offers Issue mode only when the task links an issue', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(viewButton(wrapper, 'Issue').attributes('disabled')).toBeDefined()

    mocks.tasksGet.mockResolvedValue({ ...task, associations: [issueAssoc] })
    const linked = mountView()
    await flushPromises()
    expect(viewButton(linked, 'Issue').attributes('disabled')).toBeUndefined()
  })

  it('switches to the issue view and opens it from the URL query', async () => {
    mocks.tasksGet.mockResolvedValue({ ...task, associations: [issueAssoc] })
    const wrapper = mountView()
    await flushPromises()

    await viewButton(wrapper, 'Issue').trigger('click')
    await flushPromises()
    expect(wrapper.find('.task-issue-stub').exists()).toBe(true)
    expect(wrapper.find('.properties').exists()).toBe(false)
    expect(mocks.replace).toHaveBeenCalledWith({ query: { view: 'issue' } })

    mocks.routeQuery = { view: 'issue' }
    const fromUrl = mountView()
    await flushPromises()
    expect(fromUrl.find('.task-issue-stub').exists()).toBe(true)
  })

  it('ignores an issue-mode query when the task links no issue', async () => {
    mocks.routeQuery = { view: 'issue' }
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('.task-issue-stub').exists()).toBe(false)
    expect(wrapper.find('.properties').exists()).toBe(true)
  })

  it('blurs the focused field on Escape', async () => {
    // The real EditableText renders the only free-standing input in the view;
    // the other fields are stubbed out for this suite.
    const withoutEditable = { ...stubs }
    delete withoutEditable.EditableText
    const wrapper = mount(TaskView, {
      props: { id: 't1' },
      attachTo: document.body,
      global: { stubs: withoutEditable }
    })
    await flushPromises()
    await wrapper.get('.task-title').trigger('click')
    await flushPromises()
    const entry = wrapper.get('.task-title')
    entry.element.focus()
    expect(document.activeElement).toBe(entry.element)
    await entry.trigger('keydown', { key: 'Escape' })
    expect(document.activeElement).not.toBe(entry.element)
  })

  it('copies the task id', async () => {
    const writeText = vi.fn().mockResolvedValue()
    vi.stubGlobal('navigator', { clipboard: { writeText } })

    const wrapper = mountView()
    await flushPromises()
    await wrapper.get('button[title="Copy task id: t1"]').trigger('click')
    await flushPromises()

    expect(writeText).toHaveBeenCalledWith('t1')
    expect(store.toast).toEqual({ message: 'Copied task id', isError: false })
  })

  it('deletes the task when confirmed', async () => {
    mocks.tasksRemove.mockResolvedValue(null)
    vi.stubGlobal('confirm', () => true)

    const wrapper = mountView()
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete')
      .trigger('click')
    await flushPromises()
    expect(mocks.tasksRemove).toHaveBeenCalledWith('t1')
  })

  it('renders the description as Markdown and edits it from its edit button', async () => {
    mocks.tasksGet.mockResolvedValue({
      ...task,
      description: 'A **bold** claim with [a link](https://example.com/x)'
    })
    // The real editor, so the rendered Markdown is asserted rather than a stub.
    const wrapper = mount(TaskView, {
      props: { id: 't1' },
      global: { stubs: { ...stubs, EditableText: false } }
    })
    await flushPromises()

    const description = wrapper.get('.task-description')
    expect(description.get('.md strong').text()).toBe('bold')
    expect(description.get('.md a').attributes('href')).toBe('https://example.com/x')
    expect(description.get('.md a').attributes('target')).toBe('_blank')
    expect(description.text()).not.toContain('**bold**')

    // The content is not an edit target (its own controls need the click); the
    // panel head's button opens the editor on the raw Markdown.
    await description.trigger('click')
    expect(description.find('textarea').exists()).toBe(false)

    const editButton = wrapper.get('button[aria-label="Edit the description"]')
    await editButton.trigger('click')
    // The head hides its action while the field is open.
    expect(wrapper.find('button[aria-label="Edit the description"]').exists()).toBe(false)
    // The editor replaces the field, so re-query from the view.
    const textarea = wrapper.get('textarea')
    expect(textarea.element.value).toBe('A **bold** claim with [a link](https://example.com/x)')
    await textarea.setValue('Edited')
    await textarea.trigger('blur')
    await flushPromises()
    expect(mocks.tasksUpdate).toHaveBeenCalledWith('t1', { description: 'Edited' })
  })

  it('clears palette state on unmount', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(typeof store.focusField).toBe('function')
    wrapper.unmount()
    expect(store.focusField).toBeNull()
  })

  const githubRepo = { id: 'r1', name: 'api', remote_url: 'https://github.com/acme/api.git' }

  it('creates a GitHub issue straight away when the task names one repository', async () => {
    store.repositories = [githubRepo]
    mocks.tasksGet.mockResolvedValue({ ...task, repository_ids: ['r1'] })
    mocks.githubCreateIssue.mockResolvedValue({ number: 12, url: 'https://github.com/acme/api/issues/12' })
    mocks.tasksAssociate.mockResolvedValue({})

    const wrapper = mountView()
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Create GitHub issue'))
      .trigger('click')
    await flushPromises()

    expect(mocks.githubCreateIssue).toHaveBeenCalledWith({
      repository_id: 'r1',
      title: 'My task',
      body: 'desc'
    })
    expect(mocks.tasksAssociate).toHaveBeenCalledWith('t1', {
      item: { url: 'https://github.com/acme/api/issues/12' }
    })
    expect(store.toast.message).toBe('Created GitHub issue #12')
  })

  it('asks which repository to use when none is linked', async () => {
    store.repositories = [githubRepo, { id: 'r2', name: 'tools', remote_url: 'https://github.com/acme/tools.git' }]
    mocks.githubCreateIssue.mockResolvedValue({ number: 3, url: 'https://github.com/acme/tools/issues/3' })
    mocks.tasksAssociate.mockResolvedValue({})

    // The real picker, so the choice can be made through the same dropdown the
    // repository property uses.
    const wrapper = mount(TaskView, {
      props: { id: 't1' },
      global: { stubs: { ...stubs, SearchSelect: false } }
    })
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Create GitHub issue'))
      .trigger('click')
    await flushPromises()

    // Nothing is created until a repository is chosen.
    expect(mocks.githubCreateIssue).not.toHaveBeenCalled()
    const pick = wrapper.get('.create-issue-pick')
    await pick.get('.ss-trigger').trigger('click')
    await flushPromises()
    await pick
      .findAll('.ss-option')
      .find((o) => o.text() === 'tools')
      .trigger('click')
    await flushPromises()

    expect(mocks.githubCreateIssue).toHaveBeenCalledWith({
      repository_id: 'r2',
      title: 'My task',
      body: 'desc'
    })
  })

  it('offers only the task repositories when it links several', async () => {
    store.repositories = [
      githubRepo,
      { id: 'r2', name: 'tools', remote_url: 'https://github.com/acme/tools.git' },
      { id: 'r3', name: 'other', remote_url: 'https://github.com/acme/other.git' }
    ]
    mocks.tasksGet.mockResolvedValue({ ...task, repository_ids: ['r1', 'r2'] })

    const wrapper = mount(TaskView, {
      props: { id: 't1' },
      global: { stubs: { ...stubs, SearchSelect: false } }
    })
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Create GitHub issue'))
      .trigger('click')
    await flushPromises()

    const pick = wrapper.get('.create-issue-pick')
    await pick.get('.ss-trigger').trigger('click')
    await flushPromises()
    expect(pick.findAll('.ss-option-label').map((o) => o.text())).toEqual(['api', 'tools'])
  })
})
