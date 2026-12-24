import { reactive } from 'vue'
import { api } from './api'
import { itemStatus } from './repositories/parse'
import { defaultTaskStatuses, parseTaskStatuses, statusEntry } from './statuses'
import { normalizeTaskColumns } from './taskColumns'
import {
  DEFAULT_TASK_VIEW_DEADLINE_WINDOW,
  captureTaskViewConfig,
  normalizeTaskViewConfig,
  sameTaskViewConfig
} from './taskViews'

// The grouping and sorting chosen on the tasks page are per-device view
// preferences, so they are remembered in localStorage rather than on the server.
const GROUP_BY_KEY = 'agentic.taskGroup'
const SUB_GROUP_BY_KEY = 'agentic.taskSubGroup'
const TASK_SORT_BY_KEY = 'agentic.taskSortBy'
const TASK_SORT_DIR_KEY = 'agentic.taskSortDir'
const TASK_COLUMNS_KEY = 'agentic.taskColumns'
const TASK_VIEW_KEY = 'agentic.taskView'

function readStored(key, fallback = '') {
  try {
    return localStorage.getItem(key) || fallback
  } catch {
    // Storage can be blocked (private mode); fall back to the default.
    return fallback
  }
}

function writeStored(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Not fatal: the choice still applies for this session.
  }
}

// Add or remove a value from a multi-select filter list, returning a fresh
// array so Vue sees the change.
function toggleFilterValue(list, value) {
  const current = Array.isArray(list) ? list : []
  return current.includes(value) ? current.filter((entry) => entry !== value) : [...current, value]
}

function sortTaskViews(views) {
  return [...views].sort((a, b) =>
    String(a.name || '').localeCompare(String(b.name || ''), undefined, { sensitivity: 'base' })
  )
}

function readTaskColumns() {
  try {
    const raw = localStorage.getItem(TASK_COLUMNS_KEY)
    return normalizeTaskColumns(raw ? JSON.parse(raw) : null)
  } catch {
    return normalizeTaskColumns(null)
  }
}

export const store = reactive({
  tasks: [],
  tags: [],
  people: [],
  harnesses: [],
  repositories: [],
  items: [],
  projects: [],
  settings: {},
  // The configured task statuses, in display order. The defaults keep the
  // first render working before the settings load answers.
  statuses: defaultTaskStatuses(),
  inbox: [],
  inboxCount: 0,
  loading: false,
  toast: null,
  // Search applied to the tasks page's title, description, and summary ("" means
  // no search).
  searchFilter: '',
  // Multi-select filters applied to task lists; an empty list means every value.
  tagFilter: [],
  personFilter: [],
  statusFilter: [],
  priorityFilter: [],
  repositoryFilter: [],
  projectFilter: [],
  harnessFilter: [],
  modelFilter: [],
  requesterFilter: [],
  deadlineFilter: [],
  stateFilter: [],
  // Grouping applied to the tasks page ("" means one flat list), plus an
  // optional second grouping level inside each group.
  groupBy: readStored(GROUP_BY_KEY),
  subGroupBy: readStored(SUB_GROUP_BY_KEY),
  // Sorting applied to the tasks page (updated newest first by default).
  taskSortBy: readStored(TASK_SORT_BY_KEY, 'updated'),
  taskSortDir: readStored(TASK_SORT_DIR_KEY, 'desc'),
  // The task row fields shown on the tasks page and their order.
  taskColumns: readTaskColumns(),
  // The upcoming deadlines window in days, captured by a task view.
  deadlineWindow: DEFAULT_TASK_VIEW_DEADLINE_WINDOW,
  // Saved task list views and the active one ('' is the All tasks view).
  taskViews: [],
  activeTaskViewId: '',
  lastTaskViewId: readStored(TASK_VIEW_KEY),
  // The per-device default list configuration kept while a named view is
  // active, so selecting All tasks restores what the device had before.
  defaultTaskViewConfig: null,
  // Set by the active task page so the palette can jump to its fields.
  focusField: null,
  // Focus-hint mode: press f to reveal a letter over each control.
  hintMode: false,

  async loadTasks() {
    this.tasks = await api.tasks.list()
  },
  async loadTaskViews() {
    this.taskViews = await api.taskViews.list()
    return this.taskViews
  },
  get activeTaskView() {
    return this.taskViews.find((view) => view.id === this.activeTaskViewId) || null
  },
  get taskViewDirty() {
    if (!this.activeTaskViewId || !this.activeTaskView) return false
    return !sameTaskViewConfig(captureTaskViewConfig(this), this.activeTaskView.config)
  },
  applyTaskViewConfig(config) {
    const normalized = normalizeTaskViewConfig(config)
    const filters = normalized.filters
    this.searchFilter = filters.search
    this.tagFilter = [...filters.tags]
    this.personFilter = [...filters.people]
    this.statusFilter = [...filters.statuses]
    this.priorityFilter = [...filters.priorities]
    this.repositoryFilter = [...filters.repositories]
    this.projectFilter = [...filters.projects]
    this.harnessFilter = [...filters.harnesses]
    this.modelFilter = [...filters.models]
    this.requesterFilter = [...filters.requesters]
    this.deadlineFilter = [...filters.deadlines]
    this.stateFilter = [...filters.states]
    this.groupBy = normalized.group_by
    this.subGroupBy = normalized.sub_group_by
    this.taskSortBy = normalized.sort_by
    this.taskSortDir = normalized.sort_dir
    this.taskColumns = normalized.columns.map((column) => ({ ...column }))
    this.deadlineWindow = normalized.deadline_window
  },
  selectTaskView(id) {
    const targetId = String(id || '')
    if (!targetId) {
      if (this.activeTaskViewId) {
        this.activeTaskViewId = ''
        if (this.defaultTaskViewConfig) this.applyTaskViewConfig(this.defaultTaskViewConfig)
        this.defaultTaskViewConfig = null
      }
      this.lastTaskViewId = ''
      writeStored(TASK_VIEW_KEY, '')
      return true
    }
    const view = this.taskViews.find((entry) => entry.id === targetId)
    if (!view) return false
    if (!this.activeTaskViewId) this.defaultTaskViewConfig = captureTaskViewConfig(this)
    this.applyTaskViewConfig(view.config)
    this.activeTaskViewId = view.id
    this.lastTaskViewId = view.id
    writeStored(TASK_VIEW_KEY, view.id)
    return true
  },
  revertTaskView() {
    const view = this.activeTaskView
    if (view) this.applyTaskViewConfig(view.config)
  },
  async createTaskView(name) {
    const clean = String(name || '').trim()
    if (!clean) throw new Error('Name is required')
    const config = captureTaskViewConfig(this)
    const view = await api.taskViews.create({ name: clean, config })
    if (!this.activeTaskViewId) this.defaultTaskViewConfig = config
    this.taskViews = sortTaskViews([...this.taskViews, view])
    this.activeTaskViewId = view.id
    this.lastTaskViewId = view.id
    writeStored(TASK_VIEW_KEY, view.id)
    return view
  },
  async updateActiveTaskView() {
    const view = this.activeTaskView
    if (!view) return null
    const updated = await api.taskViews.update(view.id, { config: captureTaskViewConfig(this) })
    this.taskViews = sortTaskViews(this.taskViews.map((entry) => (entry.id === updated.id ? updated : entry)))
    return updated
  },
  async renameTaskView(id, name) {
    const clean = String(name || '').trim()
    if (!clean) throw new Error('Name is required')
    const updated = await api.taskViews.update(id, { name: clean })
    this.taskViews = sortTaskViews(this.taskViews.map((entry) => (entry.id === updated.id ? updated : entry)))
    return updated
  },
  async deleteTaskView(id) {
    await api.taskViews.remove(id)
    this.taskViews = this.taskViews.filter((entry) => entry.id !== id)
    if (this.activeTaskViewId === id) {
      this.activeTaskViewId = ''
      if (this.defaultTaskViewConfig) this.applyTaskViewConfig(this.defaultTaskViewConfig)
      this.defaultTaskViewConfig = null
      this.lastTaskViewId = ''
      writeStored(TASK_VIEW_KEY, '')
    }
  },
  async loadTags() {
    this.tags = await api.tags.list()
  },
  async loadPeople() {
    this.people = await api.people.list()
  },
  async createPerson(name) {
    const person = await api.people.create({ name })
    this.people = [...this.people, person].sort((a, b) => a.name.localeCompare(b.name))
    return person
  },
  async loadHarnesses() {
    this.harnesses = await api.harnesses.list()
  },
  async loadRepositories() {
    this.repositories = await api.repositories.list()
  },
  async loadItems() {
    this.items = await api.items.list()
  },
  async loadProjects() {
    this.projects = await api.projects.list()
  },
  async loadSettings() {
    this.settings = (await api.settings.get()).effective
    this.statuses = parseTaskStatuses(this.settings.task_statuses)
    const known = new Set(this.statuses.map((status) => status.value))
    if (this.statusFilter.some((status) => !known.has(status))) {
      this.statusFilter = this.statusFilter.filter((status) => known.has(status))
    }
  },
  async loadInbox() {
    const report = await api.inbox.get()
    this.inbox = report.suggestions || []
    this.inboxCount = report.count ?? this.inbox.length
  },
  toggleTagFilter(name) {
    this.tagFilter = toggleFilterValue(this.tagFilter, name)
  },
  togglePersonFilter(id) {
    this.personFilter = toggleFilterValue(this.personFilter, id)
  },
  toggleStatusFilter(status) {
    this.statusFilter = toggleFilterValue(this.statusFilter, status)
  },
  togglePriorityFilter(value) {
    this.priorityFilter = toggleFilterValue(this.priorityFilter, String(value))
  },
  toggleRepositoryFilter(id) {
    this.repositoryFilter = toggleFilterValue(this.repositoryFilter, id)
  },
  toggleProjectFilter(id) {
    this.projectFilter = toggleFilterValue(this.projectFilter, id)
  },
  toggleHarnessFilter(id) {
    this.harnessFilter = toggleFilterValue(this.harnessFilter, id)
  },
  toggleModelFilter(model) {
    this.modelFilter = toggleFilterValue(this.modelFilter, model)
  },
  toggleRequesterFilter(id) {
    this.requesterFilter = toggleFilterValue(this.requesterFilter, id)
  },
  toggleDeadlineFilter(value) {
    this.deadlineFilter = toggleFilterValue(this.deadlineFilter, value)
  },
  toggleStateFilter(value) {
    this.stateFilter = toggleFilterValue(this.stateFilter, value)
  },
  // Set the tasks page grouping and remember it for the next visit. Choosing
  // the same field as the current sub-group clears the now-duplicate sub-group.
  setGroupBy(value) {
    this.groupBy = value
    if (!this.activeTaskViewId) writeStored(GROUP_BY_KEY, value)
    if (value && this.subGroupBy === value) this.setSubGroupBy('')
  },
  // Set the tasks page sub-grouping and remember it for the next visit.
  setSubGroupBy(value) {
    this.subGroupBy = value === this.groupBy ? '' : value
    if (!this.activeTaskViewId) writeStored(SUB_GROUP_BY_KEY, this.subGroupBy)
  },
  // Set the tasks page sort field and remember it for the next visit.
  setTaskSortBy(value) {
    this.taskSortBy = value
    if (!this.activeTaskViewId) writeStored(TASK_SORT_BY_KEY, value)
  },
  // Set and toggle the tasks page sort direction, remembered per device.
  setTaskSortDir(value) {
    this.taskSortDir = value === 'asc' ? 'asc' : 'desc'
    if (!this.activeTaskViewId) writeStored(TASK_SORT_DIR_KEY, this.taskSortDir)
  },
  toggleTaskSortDir() {
    this.setTaskSortDir(this.taskSortDir === 'asc' ? 'desc' : 'asc')
  },
  // Show or hide a task row column, remembered per device.
  toggleTaskColumn(id) {
    this.taskColumns = this.taskColumns.map((column) =>
      column.id === id ? { ...column, visible: !column.visible } : column
    )
    if (!this.activeTaskViewId) writeStored(TASK_COLUMNS_KEY, JSON.stringify(this.taskColumns))
  },
  // Replace the task column display order with the dragged order.
  reorderTaskColumns(ids) {
    const byId = new Map(this.taskColumns.map((column) => [column.id, column]))
    const ordered = ids.map((id) => byId.get(id)).filter(Boolean)
    const seen = new Set(ordered.map((column) => column.id))
    const next = [...ordered, ...this.taskColumns.filter((column) => !seen.has(column.id))]
    this.taskColumns = next
    if (!this.activeTaskViewId) writeStored(TASK_COLUMNS_KEY, JSON.stringify(this.taskColumns))
  },
  resetTaskColumns() {
    this.taskColumns = normalizeTaskColumns(null)
    if (!this.activeTaskViewId) writeStored(TASK_COLUMNS_KEY, JSON.stringify(this.taskColumns))
  },
  notify(message, isError = false) {
    this.toast = { message, isError }
    clearTimeout(this._t)
    this._t = setTimeout(() => (this.toast = null), 4000)
  },
  // A refresh that could not fetch (a missing or failing ghx/slackx) carries a
  // fetch_error; show it as an error rather than reporting a silent success.
  notifyRefresh(result, okMessage = 'Refreshed') {
    if (result?.fetch_error) this.notify(result.fetch_error, true)
    else this.notify(okMessage)
  }
})

export function taskHasTag(task, name) {
  return (task.tags || []).includes(name)
}

export function taskHasPerson(task, id) {
  return (task.person_ids || []).includes(id)
}

// A person's alias rendered with a leading @ when it is a handle (has no @)
// rather than an email. A Slack user id among the aliases is shown as the name
// slackx resolved it to, keeping the raw id beside it.
export function aliasLabel(value, names) {
  const text = String(value)
  const label = text.includes('@') ? text : `@${text}`
  const name = names?.[text]
  return name ? `${name} (${label})` : label
}

// A Slack user id: "U" followed by at least six uppercase letters or digits.
// The backend applies the same test, so both agree on what is worth resolving.
const SLACK_USER_ID_RE = /^U[A-Z0-9]{6,}$/

export function isSlackUserId(value) {
  return SLACK_USER_ID_RE.test(String(value))
}

// The display names of the Slack user ids among `values`, asked of the API in
// one read. Best effort: an id with no name is absent, so the caller keeps
// showing the raw value.
export async function resolveSlackNames(values = []) {
  const ids = [...new Set(values.filter(isSlackUserId))]
  if (!ids.length) return {}
  const data = await api.slack.users(ids).catch(() => null)
  return (data && data.names) || {}
}

// An item's source (github, slack, note, …) rendered as a human label, falling
// back to the raw value for a source with no label. SOURCE_ORDER is the display
// order for grouping and filtering items by source.
export const SOURCE_LABELS = {
  github: 'GitHub',
  slack: 'Slack',
  gdrive: 'Google Drive',
  url: 'Web',
  note: 'Note',
  commit: 'Commit',
  file: 'Path'
}

export const SOURCE_ORDER = ['github', 'slack', 'gdrive', 'url', 'note', 'commit', 'file']

export function sourceLabel(source) {
  return SOURCE_LABELS[source] || source
}

export function statusesForProject(projectId) {
  if (!projectId) return store.statuses
  const project = store.projects.find((entry) => entry.id === projectId)
  if (project?.task_statuses && project.task_statuses.length) return project.task_statuses
  return store.statuses
}

export function statusesForTask(task) {
  return statusesForProject(task?.project_id)
}

// Task status labels and emoji come from the configured list (the task's
// project list when it has one). A status the configuration dropped still
// renders (tasks in it are not silently lost): its raw value is the label.
export function statusLabel(status, projectId) {
  return statusEntry(statusesForProject(projectId), status)?.label || status
}

export function statusEmoji(status, projectId) {
  return statusEntry(statusesForProject(projectId), status)?.emoji || ''
}

export function statusClass(status, projectId) {
  const known = {
    open: 'badge',
    in_progress: 'badge run',
    in_review: 'badge review',
    rework: 'badge warn',
    blocked_on_human: 'badge warn',
    blocked_on_dependencies: 'badge warn',
    merging: 'badge run',
    done: 'badge ok',
    cancelled: 'badge',
    archived: 'badge'
  }
  if (known[status]) return known[status]
  const entry = statusEntry(statusesForProject(projectId), status)
  return entry && !entry.closed ? 'badge run' : 'badge'
}

export function isClosedStatus(status, projectId) {
  return Boolean(statusEntry(statusesForProject(projectId), status)?.closed)
}

export function statusValues(projectId) {
  return statusesForProject(projectId).map((status) => status.value)
}

export function defaultStatusValue(projectId) {
  const statuses = statusesForProject(projectId)
  return statuses.find((status) => !status.closed)?.value || statuses[0]?.value || 'open'
}

export function closedStatusValues(projectId) {
  return new Set(
    statusesForProject(projectId)
      .filter((status) => status.closed)
      .map((status) => status.value)
  )
}

// Task priority levels, 0 = low, 1 = medium, 2 = high, 3 = urgent. The store
// owns the names so the timeline, task cards, and the priority icon agree.
export const PRIORITY_NAMES = { 0: 'low', 1: 'medium', 2: 'high', 3: 'urgent' }

export function priorityLabel(priority) {
  return PRIORITY_NAMES[Number(priority)] || 'medium'
}

// A GitHub pull request item's display status, or null when the item is not a
// PR or carries no fetched state. ghx reports state as OPEN / CLOSED / MERGED,
// with a separate draft flag for an open PR.
export function prStatus(item) {
  const meta = item?.metadata_json || {}
  if (item?.kind !== 'pull_request' && meta.kind !== 'pull_request') return null
  return itemStatus(item)
}

export function timeAgo(iso) {
  if (!iso) return ''
  const then = new Date(iso).getTime()
  const secs = Math.max(0, Math.floor((Date.now() - then) / 1000))
  if (secs < 60) return 'just now'
  const mins = Math.floor(secs / 60)
  if (mins < 60) return `${mins}m ago`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(iso).toLocaleDateString()
}

// An absolute timestamp in the local zone as "YYYY-MM-DD HH:MM" (24-hour), for a
// value that should read as a date rather than an interval. Returns '' for a
// missing or unparseable value.
export function formatDateTime(iso, timeZone) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  if (timeZone) {
    // Render the wall clock in a chosen zone (such as a schedule's), instead of
    // the browser's, so a cron expression and the times it produces agree.
    try {
      const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23'
      }).formatToParts(date)
      const part = (type) => parts.find((p) => p.type === type)?.value || ''
      return `${part('year')}-${part('month')}-${part('day')} ${part('hour')}:${part('minute')}`
    } catch {
      // An unknown zone to this browser: fall back to the browser's own.
    }
  }
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

// The state of a deadline relative to now: overdue, due soon, or later. Returns
// null when there is no (parseable) deadline. The comparison is by calendar day
// so "due today" means today, whatever the time.
export function deadlineInfo(iso, now = Date.now()) {
  if (!iso) return null
  const at = new Date(iso).getTime()
  if (Number.isNaN(at)) return null
  const day = 86400000
  if (at < now) {
    const over = now - at
    const label = over < day ? 'Overdue' : `Overdue ${Math.ceil(over / day)}d`
    return { overdue: true, tone: 'danger', label }
  }
  const startOfDay = (t) => {
    const d = new Date(t)
    d.setHours(0, 0, 0, 0)
    return d.getTime()
  }
  const days = Math.round((startOfDay(at) - startOfDay(now)) / day)
  if (days === 0) return { overdue: false, tone: 'warn', label: 'Due today' }
  if (days === 1) return { overdue: false, tone: 'warn', label: 'Due tomorrow' }
  return { overdue: false, tone: '', label: `Due in ${days}d` }
}

// A deadline rendered in the reader's local time zone as "YYYY-MM-DD HH:MM"
// (24-hour), the same absolute format as formatDateTime.
export function formatDeadline(iso) {
  return formatDateTime(iso)
}

// An active snooze: the task is off the focus stack until this moment. A
// snooze in the past has already ended and returns null.
export function snoozeInfo(task, now = Date.now()) {
  const iso = task?.snoozed_until
  if (!iso) return null
  const at = new Date(iso).getTime()
  if (Number.isNaN(at) || at <= now) return null
  return { until: iso, label: `Snoozed until ${formatDeadline(iso)}` }
}

// A task waiting on a person. The wait is parked while there is no follow-up
// date, or while the date is still ahead; `due` marks a follow-up that has
// come around (or passed), which is when the task rejoins the stack.
export function waitingInfo(task, now = Date.now()) {
  const personId = task?.waiting_on_person_id
  if (!personId) return null
  const followUpAt = task.follow_up_at || null
  const at = followUpAt ? new Date(followUpAt).getTime() : null
  const due = at !== null && !Number.isNaN(at) && at <= now
  return { personId, name: task.waiting_on_name || null, followUpAt, due }
}

// Why a task is off the stack right now, or null when it belongs there. The
// server applies the same rule in `stack.parked_reason`.
export function parkedInfo(task, now = Date.now()) {
  const snooze = snoozeInfo(task, now)
  if (snooze) return { kind: 'snoozed', ...snooze }
  const waiting = waitingInfo(task, now)
  if (waiting && (!waiting.followUpAt || !waiting.due)) return { kind: 'waiting', ...waiting }
  return null
}

export function formatDuration(ms) {
  const secs = Math.max(0, Math.floor((ms || 0) / 1000))
  if (secs < 60) return '<1m'
  const mins = Math.floor(secs / 60)
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ${mins % 60}m`
  const days = Math.floor(hours / 24)
  return `${days}d ${hours % 24}h`
}

// Total time a task spent in each status, reconstructed from its status changes.
// The first change's "from" is the status at creation; with no changes the task
// has held its current status since it was created. Spans are returned in the
// order the statuses were first entered.
export function statusDurations(task, events, now = Date.now()) {
  if (!task || !task.created_at) return []
  const created = new Date(task.created_at).getTime()
  if (Number.isNaN(created)) return []

  const transitions = (events || [])
    .map((event) => {
      const delta = event?.data_json?.changes?.status
      if (!delta || !delta.from || !delta.to || delta.from === delta.to) return null
      const at = new Date(event.created_at).getTime()
      if (Number.isNaN(at)) return null
      return { at, from: delta.from, to: delta.to }
    })
    .filter(Boolean)
    .sort((a, b) => a.at - b.at)

  const spans = []
  const add = (status, ms) => {
    if (!status || ms <= 0) return
    const existing = spans.find((span) => span.status === status)
    if (existing) existing.ms += ms
    else spans.push({ status, ms })
  }

  let current = transitions.length ? transitions[0].from : task.status
  let cursor = created
  for (const transition of transitions) {
    add(current, transition.at - cursor)
    current = transition.to
    cursor = transition.at
  }
  add(current, Math.max(0, now - cursor))
  return spans
}
