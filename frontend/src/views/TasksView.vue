<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  deadlineInfo,
  isClosedStatus,
  priorityLabel,
  snoozeInfo,
  statusLabel,
  statusesForProject,
  store,
  taskHasPerson,
  taskHasTag,
  waitingInfo
} from '../store'
import { TASK_GROUPINGS, groupTasks } from '../taskGroups'
import { TASK_SORTS, sortTasks } from '../taskSort'
import { TASK_COLUMNS } from '../taskColumns'
import { TASK_VIEW_DEADLINE_WINDOWS } from '../taskViews'
import { api } from '../api'
import StatusIcon from '../components/StatusIcon.vue'
import PrioritySelect from '../components/PrioritySelect.vue'
import SearchSelect from '../components/SearchSelect.vue'
import StatusSelect from '../components/StatusSelect.vue'
import TagInput from '../components/TagInput.vue'
import TaskCard from '../components/TaskCard.vue'
import TaskRow from '../components/TaskRow.vue'

const priorityValue = (p) => String(p.priority ?? 2)

function matchesDeadlineValue(p, value) {
  const info = deadlineInfo(p.deadline)
  if (value === 'none') return !info
  if (!info) return false
  if (value === 'overdue') return info.overdue
  return !info.overdue && new Date(p.deadline).getTime() <= Date.now() + 7 * 86400000
}

function matchesStateValue(p, value) {
  return value === 'waiting' ? Boolean(waitingInfo(p)) : Boolean(snoozeInfo(p))
}

// One predicate per filter facet. Within a facet any selected value matches
// (OR); across facets every active facet must match (AND). Status is handled
// separately because the default view hides closed statuses while the status
// badges count them all.
const FILTER_TESTS = {
  search: (p) => {
    const q = store.searchFilter.trim().toLowerCase()
    if (!q) return true
    return [p.title, p.description, p.summary].some((value) => (value || '').toLowerCase().includes(q))
  },
  tag: (p) => !store.tagFilter.length || store.tagFilter.some((name) => taskHasTag(p, name)),
  person: (p) => !store.personFilter.length || store.personFilter.some((id) => taskHasPerson(p, id)),
  priority: (p) => !store.priorityFilter.length || store.priorityFilter.includes(priorityValue(p)),
  repository: (p) =>
    !store.repositoryFilter.length || store.repositoryFilter.some((id) => (p.repository_ids || []).includes(id)),
  project: (p) => !store.projectFilter.length || store.projectFilter.includes(p.project_id),
  harness: (p) => !store.harnessFilter.length || store.harnessFilter.includes(p.effective_harness_id || p.harness_id),
  model: (p) => !store.modelFilter.length || store.modelFilter.includes(p.effective_model || p.model || ''),
  requester: (p) =>
    !store.requesterFilter.length || store.requesterFilter.some((id) => (p.requester_ids || []).includes(id)),
  deadline: (p) => !store.deadlineFilter.length || store.deadlineFilter.some((value) => matchesDeadlineValue(p, value)),
  state: (p) => !store.stateFilter.length || store.stateFilter.some((value) => matchesStateValue(p, value))
}

const matchesFilters = (p, except = '') =>
  Object.entries(FILTER_TESTS).every(([key, test]) => key === except || test(p))

const byStatus = (p) =>
  store.statusFilter.length ? store.statusFilter.includes(p.status) : !isClosedStatus(p.status, p.project_id)

// The statuses the page shows: the selected project's list, or the union of
// the app-level statuses and every project's statuses when viewing them all.
const pageStatuses = computed(() => {
  if (store.projectFilter.length === 1) return statusesForProject(store.projectFilter[0])
  const byValue = new Map()
  for (const status of store.statuses) byValue.set(status.value, status)
  for (const project of store.projects) {
    if (!project.task_statuses?.length) continue
    for (const status of project.task_statuses) {
      if (!byValue.has(status.value)) byValue.set(status.value, status)
    }
  }
  return [...byValue.values()]
})
const pageStatusLabel = (value) =>
  pageStatuses.value.find((status) => status.value === value)?.label || statusLabel(value)
const statusProjectId = computed(() => (store.projectFilter.length === 1 ? store.projectFilter[0] : ''))

const countFor = (test, except) => store.tasks.filter((p) => byStatus(p) && matchesFilters(p, except) && test(p)).length

const counts = computed(() => {
  const c = Object.fromEntries(pageStatuses.value.map((status) => [status.value, 0]))
  for (const p of store.tasks.filter((p) => matchesFilters(p))) c[p.status] = (c[p.status] || 0) + 1
  return c
})

// The tasks shown in the selectable list. The default view is the work still
// in flight (not finished or abandoned); a status badge at the top narrows it
// to a single status instead. Every other filter applies on top of either.
const visible = computed(() => store.tasks.filter(byStatus).filter((p) => matchesFilters(p)))

const capitalize = (value) => value.charAt(0).toUpperCase() + value.slice(1)

const priorityFilters = computed(() =>
  [3, 2, 1, 0].map((value) => ({
    value: String(value),
    label: capitalize(priorityLabel(value)),
    count: countFor((p) => priorityValue(p) === String(value), 'priority')
  }))
)

const usedRepositories = computed(() => {
  const ids = new Set()
  for (const p of store.tasks.filter(byStatus)) for (const id of p.repository_ids || []) ids.add(id)
  return store.repositories.filter((repository) => ids.has(repository.id))
})

const repositoryFilters = computed(() =>
  usedRepositories.value.map((repository) => ({
    value: repository.id,
    label: repository.name,
    count: countFor((p) => (p.repository_ids || []).includes(repository.id), 'repository')
  }))
)

const projectFilters = computed(() => {
  const ids = new Set(
    store.tasks
      .filter(byStatus)
      .map((p) => p.project_id)
      .filter(Boolean)
  )
  return store.projects
    .filter((project) => ids.has(project.id))
    .map((project) => ({
      value: project.id,
      label: project.name,
      count: countFor((p) => p.project_id === project.id, 'project')
    }))
})

const harnessFilters = computed(() => {
  const ids = new Set(
    store.tasks
      .filter(byStatus)
      .map((p) => p.effective_harness_id || p.harness_id)
      .filter(Boolean)
  )
  return store.harnesses
    .filter((harness) => ids.has(harness.id))
    .map((harness) => ({
      value: harness.id,
      label: harness.name,
      count: countFor((p) => (p.effective_harness_id || p.harness_id) === harness.id, 'harness')
    }))
})

const modelFilters = computed(() => {
  const models = new Set(
    store.tasks
      .filter(byStatus)
      .map((p) => String(p.effective_model || p.model || '').trim())
      .filter(Boolean)
  )
  return [...models]
    .sort((a, b) => a.localeCompare(b))
    .map((model) => ({
      value: model,
      label: model,
      count: countFor((p) => String(p.effective_model || p.model || '').trim() === model, 'model')
    }))
})

const requesterFilters = computed(() => {
  const ids = new Set()
  for (const p of store.tasks.filter(byStatus)) for (const id of p.requester_ids || []) ids.add(id)
  return store.people
    .filter((person) => ids.has(person.id))
    .map((person) => ({
      value: person.id,
      label: person.name,
      count: countFor((p) => (p.requester_ids || []).includes(person.id), 'requester')
    }))
})

// The deadline and deferral filters describe a state rather than a fixed list of
// values, so their options carry counts over the corresponding predicate.
const DEADLINE_OPTIONS = [
  { value: 'overdue', label: 'Overdue' },
  { value: 'soon', label: 'Due soon' },
  { value: 'none', label: 'No deadline' }
]
const STATE_OPTIONS = [
  { value: 'waiting', label: 'Waiting' },
  { value: 'snoozed', label: 'Snoozed' }
]
const deadlineFilters = computed(() =>
  DEADLINE_OPTIONS.map((option) => ({
    ...option,
    count: countFor((p) => matchesDeadlineValue(p, option.value), 'deadline')
  }))
)
const stateFilters = computed(() =>
  STATE_OPTIONS.map((option) => ({
    ...option,
    count: countFor((p) => matchesStateValue(p, option.value), 'state')
  }))
)

const hasExtraFilter = computed(() =>
  Boolean(
    store.searchFilter ||
    store.priorityFilter.length ||
    store.repositoryFilter.length ||
    store.projectFilter.length ||
    store.harnessFilter.length ||
    store.modelFilter.length ||
    store.requesterFilter.length ||
    store.deadlineFilter.length ||
    store.stateFilter.length
  )
)

const activeFilterCount = computed(
  () =>
    (store.searchFilter ? 1 : 0) +
    store.tagFilter.length +
    store.personFilter.length +
    store.statusFilter.length +
    store.priorityFilter.length +
    store.repositoryFilter.length +
    store.projectFilter.length +
    store.harnessFilter.length +
    store.modelFilter.length +
    store.requesterFilter.length +
    store.deadlineFilter.length +
    store.stateFilter.length
)

// One option-search box per filter facet, kept only for the open pop-up.
// A filter still applies to its selected values even when the search hides them.
const emptyFilterSearch = () => ({
  tag: '',
  person: '',
  status: '',
  priority: '',
  repository: '',
  project: '',
  harness: '',
  model: '',
  requester: '',
  deadline: '',
  state: ''
})
const filterSearch = ref(emptyFilterSearch())

function matchesOptionSearch(label, query) {
  const q = String(query || '')
    .trim()
    .toLowerCase()
  return (
    !q ||
    String(label || '')
      .toLowerCase()
      .includes(q)
  )
}

function clearTaskFilters() {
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
  filterSearch.value = emptyFilterSearch()
}

// The pop-up panels: filters and display options. Only one is open at a time;
// both close on a click outside or Escape.
const filtersOpen = ref(false)
const displayOpen = ref(false)
const filtersRoot = ref(null)
const displayRoot = ref(null)

function toggleFilters() {
  filtersOpen.value = !filtersOpen.value
  displayOpen.value = false
}

function toggleDisplay() {
  displayOpen.value = !displayOpen.value
  filtersOpen.value = false
}

function onDocumentClick(event) {
  if (filtersOpen.value && filtersRoot.value && !filtersRoot.value.contains(event.target)) filtersOpen.value = false
  if (displayOpen.value && displayRoot.value && !displayRoot.value.contains(event.target)) displayOpen.value = false
}

function onKeydown(event) {
  if (event.key === 'Escape') {
    filtersOpen.value = false
    displayOpen.value = false
  }
}

const visibleTaskColumns = computed(() =>
  store.taskColumns.filter((column) => column.visible).map((column) => column.id)
)

// Column drag and drop inside the display pop-up: while a drag runs,
// `columnOrder` holds the ids in the on-screen order. The store is updated once
// the pointer is released.
const columnListEl = ref(null)
const dragColumnId = ref(null)
const columnOrder = ref(null)
const columnMoved = ref(false)

const taskColumnOptions = computed(() => {
  const columns = store.taskColumns.map((column) => ({
    ...column,
    label: TASK_COLUMNS.find((entry) => entry.id === column.id)?.label || column.id
  }))
  if (!columnOrder.value) return columns
  const byId = new Map(columns.map((column) => [column.id, column]))
  return columnOrder.value.map((id) => byId.get(id)).filter(Boolean)
})

const columnLabel = (id) => TASK_COLUMNS.find((column) => column.id === id)?.label || id

function columnTargetIndex(rows, y) {
  const raw = rows.findIndex((row) => {
    const rect = row.getBoundingClientRect()
    return y < rect.top + rect.height / 2
  })
  return raw === -1 ? rows.length : raw
}

function onColumnDragMove(event) {
  if (!dragColumnId.value || !columnListEl.value || !columnOrder.value) return
  const rows = [...columnListEl.value.querySelectorAll('[data-task-column-id]')]
  const current = columnOrder.value.indexOf(dragColumnId.value)
  if (current === -1 || !rows.length) return
  const raw = columnTargetIndex(rows, event.clientY)
  const target = Math.max(0, Math.min(rows.length - 1, raw > current ? raw - 1 : raw))
  if (target === current) return
  const next = [...columnOrder.value]
  next.splice(current, 1)
  next.splice(target, 0, dragColumnId.value)
  columnOrder.value = next
  columnMoved.value = true
}

function removeColumnDragListeners() {
  window.removeEventListener('pointermove', onColumnDragMove)
  window.removeEventListener('pointerup', endColumnDrag)
  window.removeEventListener('pointercancel', endColumnDrag)
}

function endColumnDrag() {
  removeColumnDragListeners()
  const ids = columnOrder.value
  const changed = columnMoved.value
  dragColumnId.value = null
  columnMoved.value = false
  columnOrder.value = null
  if (ids && changed) store.reorderTaskColumns(ids)
}

function startColumnDrag(column, event) {
  if (event.button !== undefined && event.button !== 0) return
  event.preventDefault()
  dragColumnId.value = column.id
  columnOrder.value = store.taskColumns.map((entry) => entry.id)
  columnMoved.value = false
  window.addEventListener('pointermove', onColumnDragMove)
  window.addEventListener('pointerup', endColumnDrag)
  window.addEventListener('pointercancel', endColumnDrag)
}

// The tasks in the chosen sort order. Sections keep this order within each
// group.
const sortedVisible = computed(() =>
  sortTasks(visible.value, store.taskSortBy, store.taskSortDir, { statuses: pageStatuses.value })
)

// The list split into sections for the chosen grouping, or a single unlabeled
// section (the flat list) when no grouping is set. A sub-grouping splits each
// group the same way. Grouping is presentational: it does not change which
// tasks are visible.
const sections = computed(() => {
  const options = {
    people: store.people,
    repositories: store.repositories,
    projects: store.projects,
    statuses: pageStatuses.value
  }
  const groups = store.groupBy
    ? groupTasks(sortedVisible.value, store.groupBy, options)
    : [{ key: '', label: null, tasks: sortedVisible.value }]
  if (!store.subGroupBy || store.subGroupBy === store.groupBy) return groups
  return groups.map((group) => ({
    ...group,
    subgroups: groupTasks(group.tasks, store.subGroupBy, options)
  }))
})

// People linked to at least one in-flight task, with how many each has. Each
// button narrows the page to the tasks linked to that person.
const peopleFilters = computed(() => {
  const byPerson = {}
  for (const p of store.tasks) {
    if (isClosedStatus(p.status)) continue
    for (const id of p.person_ids || []) byPerson[id] = (byPerson[id] || 0) + 1
  }
  return store.people
    .filter((person) => byPerson[person.id])
    .map((person) => ({ id: person.id, name: person.name, count: byPerson[person.id] }))
})

const personFilterName = computed(() =>
  store.personFilter
    .map((id) => store.people.find((person) => person.id === id)?.name)
    .filter(Boolean)
    .join(', ')
)

// Deadlines coming up: in-flight tasks whose deadline falls within the selected
// window, soonest first. Overdue deadlines always qualify (they are <= the
// window) and sort to the top, which is where they belong.
const upcomingDeadlines = computed(() => {
  const cutoff = Date.now() + store.deadlineWindow * 86400000
  return store.tasks
    .filter((p) => p.deadline && !isClosedStatus(p.status))
    .filter((p) => new Date(p.deadline).getTime() <= cutoff)
    .filter((p) => matchesFilters(p))
    .sort((a, b) => new Date(a.deadline) - new Date(b.deadline))
})

// The status badges at the top double as filters: click one to show only the
// tasks in that status, click it again to return to the in-flight list.
const STATUS_TONES = {
  open: '',
  in_progress: 'run',
  in_review: 'review',
  rework: 'warn',
  blocked_on_human: 'warn',
  blocked_on_dependencies: 'warn',
  merging: 'run',
  done: 'ok',
  cancelled: '',
  archived: ''
}
const STATUS_BADGES = computed(() =>
  pageStatuses.value.map((status) => ({
    value: status.value,
    label: status.label,
    tone: STATUS_TONES[status.value] ?? (status.closed ? '' : 'run')
  }))
)

// The options each facet's search box leaves visible.
const visibleTagFilters = computed(() =>
  store.tags.filter((tag) => matchesOptionSearch(tag.name, filterSearch.value.tag))
)
const visiblePeopleFilters = computed(() =>
  peopleFilters.value.filter((person) => matchesOptionSearch(person.name, filterSearch.value.person))
)
const visibleStatusBadges = computed(() =>
  STATUS_BADGES.value.filter((badge) => matchesOptionSearch(badge.label, filterSearch.value.status))
)
const visiblePriorityFilters = computed(() =>
  priorityFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.priority))
)
const visibleRepositoryFilters = computed(() =>
  repositoryFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.repository))
)
const visibleProjectFilters = computed(() =>
  projectFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.project))
)
const visibleHarnessFilters = computed(() =>
  harnessFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.harness))
)
const visibleModelFilters = computed(() =>
  modelFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.model))
)
const visibleRequesterFilters = computed(() =>
  requesterFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.requester))
)
const visibleDeadlineFilters = computed(() =>
  deadlineFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.deadline))
)
const visibleStateFilters = computed(() =>
  stateFilters.value.filter((option) => matchesOptionSearch(option.label, filterSearch.value.state))
)

// Change a task's status straight from its row.
async function changeStatus(task, status) {
  if (status === task.status) return
  const previous = task.status
  task.status = status
  try {
    await api.tasks.update(task.id, { status })
  } catch (e) {
    task.status = previous
    store.notify(e.message, true)
  }
}

// Change a task's priority from the circle in its row.
async function changePriority(task, priority) {
  const value = Number(priority)
  if (value === task.priority) return
  const previous = task.priority
  task.priority = value
  try {
    await api.tasks.update(task.id, { priority: value })
  } catch (e) {
    task.priority = previous
    store.notify(e.message, true)
  }
}

// --- Bulk edit -------------------------------------------------------------

const selected = ref([])
const bulkStatus = ref('')
// '' means "leave the priority alone"; 0 is a real priority, so this cannot be
// checked for truthiness.
const bulkPriority = ref('')
const bulkProject = ref('')
const addTags = ref([])
const removeTags = ref([])
const applying = ref(false)
const deleting = ref(false)
const bulkProjectOptions = computed(() => store.projects.map((project) => ({ value: project.id, label: project.name })))

const selectedSet = computed(() => new Set(selected.value))
const allSelected = computed(() => visible.value.length > 0 && selected.value.length === visible.value.length)
const canApply = computed(
  () =>
    selected.value.length > 0 &&
    (bulkStatus.value ||
      bulkPriority.value !== '' ||
      bulkProject.value ||
      addTags.value.length ||
      removeTags.value.length)
)

// Choosing a target project swaps the status picker to that project's list;
// drop a chosen status the new project does not define.
watch(bulkProject, (projectId) => {
  if (!bulkStatus.value) return
  if (!statusesForProject(projectId).some((status) => status.value === bulkStatus.value)) {
    bulkStatus.value = ''
  }
})

function resetBulk() {
  selected.value = []
  bulkStatus.value = ''
  bulkPriority.value = ''
  bulkProject.value = ''
  addTags.value = []
  removeTags.value = []
}

// Changing a filter hides some rows; drop any selection that goes with them
// so a bulk edit only ever touches what is on screen.
watch(
  () => [
    store.searchFilter,
    store.tagFilter,
    store.personFilter,
    store.statusFilter,
    store.priorityFilter,
    store.repositoryFilter,
    store.projectFilter,
    store.harnessFilter,
    store.modelFilter,
    store.requesterFilter,
    store.deadlineFilter,
    store.stateFilter
  ],
  resetBulk
)

// Switching views changes the rows on screen, so drop the bulk selection too.
watch(() => store.activeTaskViewId, resetBulk)

function toggle(id) {
  selected.value = selectedSet.value.has(id) ? selected.value.filter((x) => x !== id) : [...selected.value, id]
}

function toggleAll() {
  selected.value = allSelected.value ? [] : visible.value.map((p) => p.id)
}

async function applyBulk() {
  if (!canApply.value || applying.value) return
  applying.value = true
  try {
    const body = { ids: selected.value }
    if (bulkStatus.value) body.status = bulkStatus.value
    if (bulkPriority.value !== '') body.priority = Number(bulkPriority.value)
    if (bulkProject.value) body.project_id = bulkProject.value
    if (addTags.value.length) body.add_tags = addTags.value
    if (removeTags.value.length) body.remove_tags = removeTags.value
    const result = await api.tasks.bulkUpdate(body)
    await store.loadTasks()
    const n = result?.updated?.length ?? selected.value.length
    store.notify(`Updated ${n} task${n === 1 ? '' : 's'}`)
    resetBulk()
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    applying.value = false
  }
}

// Deleting is irreversible, so it asks first and reports how many tasks went.
async function deleteSelected() {
  if (!selected.value.length || deleting.value) return
  const n = selected.value.length
  if (!confirm(`Delete ${n} selected task${n === 1 ? '' : 's'}? This cannot be undone.`)) return
  deleting.value = true
  try {
    const result = await api.tasks.bulkRemove(selected.value)
    await store.loadTasks()
    const gone = result?.deleted?.length ?? n
    store.notify(`Deleted ${gone} task${gone === 1 ? '' : 's'}`)
    resetBulk()
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    deleting.value = false
  }
}

// --- Named views ------------------------------------------------------------
const route = useRoute()
const router = useRouter()
const viewsLoaded = ref(false)
const viewFormMode = ref('')
const viewName = ref('')
const viewSaving = ref(false)
const viewNameInput = ref(null)

function syncViewQuery(id) {
  const query = route.query || {}
  const hasQuery = Object.prototype.hasOwnProperty.call(query, 'view')
  if (id ? query.view === id : !hasQuery) return
  const next = { ...query }
  if (id) next.view = id
  else delete next.view
  router.replace({ path: route.path || '/', query: next })
}

async function initTaskViews() {
  try {
    await store.loadTaskViews()
  } catch {
    // The page still works as the default All tasks view if this request fails.
  }
  viewsLoaded.value = true
  const query = route.query || {}
  const hasQuery = Object.prototype.hasOwnProperty.call(query, 'view')
  const queryId = typeof query.view === 'string' ? query.view : ''
  const wanted = hasQuery ? queryId : store.lastTaskViewId || ''
  if (wanted && store.taskViews.some((view) => view.id === wanted)) {
    store.selectTaskView(wanted)
    syncViewQuery(wanted)
    return
  }
  store.selectTaskView('')
  if (hasQuery) syncViewQuery('')
}

watch(
  () => route.query?.view,
  (value) => {
    if (!viewsLoaded.value) return
    const id = typeof value === 'string' ? value : ''
    if (id === store.activeTaskViewId) return
    if (id && store.selectTaskView(id)) return
    store.selectTaskView('')
    syncViewQuery('')
  }
)

function selectView(id) {
  if (id === store.activeTaskViewId) return
  if (viewFormMode.value) cancelViewForm()
  if (id && !store.selectTaskView(id)) {
    store.notify('That view no longer exists', true)
    return
  }
  if (!id) store.selectTaskView('')
  syncViewQuery(store.activeTaskViewId)
}

function focusViewName() {
  nextTick(() => viewNameInput.value?.focus())
}

function openCreateViewForm() {
  viewFormMode.value = 'create'
  viewName.value = ''
  focusViewName()
}

function openRenameViewForm() {
  const view = store.activeTaskView
  if (!view) return
  viewFormMode.value = 'rename'
  viewName.value = view.name
  focusViewName()
}

function cancelViewForm() {
  viewFormMode.value = ''
  viewName.value = ''
}

async function submitViewForm() {
  const name = viewName.value.trim()
  if (!name || viewSaving.value) return
  viewSaving.value = true
  try {
    if (viewFormMode.value === 'rename' && store.activeTaskView) {
      await store.renameTaskView(store.activeTaskView.id, name)
    } else {
      await store.createTaskView(name)
      syncViewQuery(store.activeTaskViewId)
    }
    viewFormMode.value = ''
    viewName.value = ''
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    viewSaving.value = false
  }
}

async function saveActiveView() {
  if (!store.activeTaskView) return
  try {
    await store.updateActiveTaskView()
    store.notify('View saved')
  } catch (e) {
    store.notify(e.message, true)
  }
}

function revertActiveView() {
  store.revertTaskView()
}

async function deleteActiveView() {
  const view = store.activeTaskView
  if (!view) return
  if (!confirm(`Delete view "${view.name}"?`)) return
  try {
    await store.deleteTaskView(view.id)
    syncViewQuery('')
    store.notify('View deleted')
  } catch (e) {
    store.notify(e.message, true)
  }
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
  store.loadTasks()
  store.loadPeople().catch(() => {})
  store.loadRepositories().catch(() => {})
  store.loadProjects().catch(() => {})
  store.loadHarnesses().catch(() => {})
  initTaskViews()
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
  removeColumnDragListeners()
})
</script>

<template>
  <div class="tasks-page" :class="{ 'has-bulk-bar': selected.length }">
    <div class="row tasks-toolbar">
      <h1 class="grow">Tasks</h1>
      <div ref="filtersRoot" class="task-popover-wrap">
        <button
          class="btn sm"
          type="button"
          aria-haspopup="true"
          :aria-expanded="filtersOpen ? 'true' : 'false'"
          @click="toggleFilters"
        >
          Filters
          <span v-if="activeFilterCount" class="faint">· {{ activeFilterCount }}</span>
        </button>
        <div v-if="filtersOpen" class="task-popover task-filters-popover" role="dialog" aria-label="Filters">
          <div class="task-popover-head">
            <h2>Filters</h2>
            <span class="faint">{{ activeFilterCount ? `${activeFilterCount} selected` : 'No filters selected' }}</span>
          </div>

          <div class="task-filters-body">
            <div class="task-filter-bar">
              <input
                v-model="store.searchFilter"
                type="search"
                class="input task-search"
                placeholder="Search title, description, or summary…"
                aria-label="Search tasks"
              />
            </div>

            <div class="task-filters-grid">
              <div v-if="store.tags.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Tag</span>
                  <input
                    v-model="filterSearch.tag"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a tag…"
                    aria-label="Search tag options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by tag">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.tagFilter.length }"
                    type="button"
                    title="Show every task"
                    @click="store.tagFilter = []"
                  >
                    All
                  </button>
                  <button
                    v-for="tag in visibleTagFilters"
                    :key="tag.name"
                    class="tag-filter"
                    :class="{ active: store.tagFilter.includes(tag.name) }"
                    :aria-pressed="store.tagFilter.includes(tag.name)"
                    type="button"
                    :title="`Show tasks tagged ${tag.name}`"
                    @click="store.toggleTagFilter(tag.name)"
                  >
                    {{ tag.name }} <span class="count">{{ tag.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleTagFilters.length" class="faint task-filter-empty">
                  No tags match "{{ filterSearch.tag }}".
                </p>
              </div>

              <div v-if="peopleFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Person</span>
                  <input
                    v-model="filterSearch.person"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a person…"
                    aria-label="Search person options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by person">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.personFilter.length }"
                    type="button"
                    title="Show tasks for anyone"
                    @click="store.personFilter = []"
                  >
                    Anyone
                  </button>
                  <button
                    v-for="person in visiblePeopleFilters"
                    :key="person.id"
                    class="tag-filter"
                    :class="{ active: store.personFilter.includes(person.id) }"
                    :aria-pressed="store.personFilter.includes(person.id)"
                    type="button"
                    :title="`Show tasks linked to ${person.name}`"
                    @click="store.togglePersonFilter(person.id)"
                  >
                    {{ person.name }} <span class="count">{{ person.count }}</span>
                  </button>
                </div>
                <p v-if="!visiblePeopleFilters.length" class="faint task-filter-empty">
                  No people match "{{ filterSearch.person }}".
                </p>
              </div>

              <div class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Status</span>
                  <input
                    v-model="filterSearch.status"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a status…"
                    aria-label="Search status options"
                  />
                </label>
                <div class="pill-group" role="group" aria-label="Filter by status">
                  <button
                    v-for="badge in visibleStatusBadges"
                    :key="badge.value"
                    type="button"
                    class="badge status-badge"
                    :class="[badge.tone, { active: store.statusFilter.includes(badge.value) }]"
                    :aria-pressed="store.statusFilter.includes(badge.value)"
                    :title="`Show ${pageStatusLabel(badge.value).toLowerCase()} tasks`"
                    @click="store.toggleStatusFilter(badge.value)"
                  >
                    <StatusIcon :status="badge.value" :label="badge.label" :project-id="statusProjectId" />
                    {{ badge.label }} {{ counts[badge.value] }}
                  </button>
                </div>
                <p v-if="!visibleStatusBadges.length" class="faint task-filter-empty">
                  No statuses match "{{ filterSearch.status }}".
                </p>
              </div>

              <div class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Priority</span>
                  <input
                    v-model="filterSearch.priority"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a priority…"
                    aria-label="Search priority options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by priority">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.priorityFilter.length }"
                    type="button"
                    title="Show every priority"
                    @click="store.priorityFilter = []"
                  >
                    Any priority
                  </button>
                  <button
                    v-for="option in visiblePriorityFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.priorityFilter.includes(option.value) }"
                    :aria-pressed="store.priorityFilter.includes(option.value)"
                    type="button"
                    :title="`Show ${option.label.toLowerCase()} priority tasks`"
                    @click="store.togglePriorityFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visiblePriorityFilters.length" class="faint task-filter-empty">
                  No priorities match "{{ filterSearch.priority }}".
                </p>
              </div>

              <div v-if="repositoryFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Repository</span>
                  <input
                    v-model="filterSearch.repository"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a repository…"
                    aria-label="Search repository options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by repository">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.repositoryFilter.length }"
                    type="button"
                    title="Show every repository"
                    @click="store.repositoryFilter = []"
                  >
                    Any repository
                  </button>
                  <button
                    v-for="option in visibleRepositoryFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.repositoryFilter.includes(option.value) }"
                    :aria-pressed="store.repositoryFilter.includes(option.value)"
                    type="button"
                    :title="`Show tasks in ${option.label}`"
                    @click="store.toggleRepositoryFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleRepositoryFilters.length" class="faint task-filter-empty">
                  No repositories match "{{ filterSearch.repository }}".
                </p>
              </div>

              <div v-if="projectFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Project</span>
                  <input
                    v-model="filterSearch.project"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a project…"
                    aria-label="Search project options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by project">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.projectFilter.length }"
                    type="button"
                    title="Show every project"
                    @click="store.projectFilter = []"
                  >
                    Any project
                  </button>
                  <button
                    v-for="option in visibleProjectFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.projectFilter.includes(option.value) }"
                    :aria-pressed="store.projectFilter.includes(option.value)"
                    type="button"
                    :title="`Show tasks in ${option.label}`"
                    @click="store.toggleProjectFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleProjectFilters.length" class="faint task-filter-empty">
                  No projects match "{{ filterSearch.project }}".
                </p>
              </div>

              <div v-if="harnessFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Executor</span>
                  <input
                    v-model="filterSearch.harness"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find an executor…"
                    aria-label="Search executor options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by executor">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.harnessFilter.length }"
                    type="button"
                    title="Show every executor"
                    @click="store.harnessFilter = []"
                  >
                    Any executor
                  </button>
                  <button
                    v-for="option in visibleHarnessFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.harnessFilter.includes(option.value) }"
                    :aria-pressed="store.harnessFilter.includes(option.value)"
                    type="button"
                    :title="`Show tasks on ${option.label}`"
                    @click="store.toggleHarnessFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleHarnessFilters.length" class="faint task-filter-empty">
                  No executors match "{{ filterSearch.harness }}".
                </p>
              </div>

              <div v-if="modelFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Model</span>
                  <input
                    v-model="filterSearch.model"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a model…"
                    aria-label="Search model options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by model">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.modelFilter.length }"
                    type="button"
                    title="Show every model"
                    @click="store.modelFilter = []"
                  >
                    Any model
                  </button>
                  <button
                    v-for="option in visibleModelFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.modelFilter.includes(option.value) }"
                    :aria-pressed="store.modelFilter.includes(option.value)"
                    type="button"
                    :title="`Show tasks on ${option.label}`"
                    @click="store.toggleModelFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleModelFilters.length" class="faint task-filter-empty">
                  No models match "{{ filterSearch.model }}".
                </p>
              </div>

              <div v-if="requesterFilters.length" class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Requested by</span>
                  <input
                    v-model="filterSearch.requester"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a requester…"
                    aria-label="Search requester options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by requester">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.requesterFilter.length }"
                    type="button"
                    title="Show tasks from anyone"
                    @click="store.requesterFilter = []"
                  >
                    Anyone
                  </button>
                  <button
                    v-for="option in visibleRequesterFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.requesterFilter.includes(option.value) }"
                    :aria-pressed="store.requesterFilter.includes(option.value)"
                    type="button"
                    :title="`Show tasks requested by ${option.label}`"
                    @click="store.toggleRequesterFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleRequesterFilters.length" class="faint task-filter-empty">
                  No requesters match "{{ filterSearch.requester }}".
                </p>
              </div>

              <div class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">Deadline</span>
                  <input
                    v-model="filterSearch.deadline"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a deadline…"
                    aria-label="Search deadline options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by deadline">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.deadlineFilter.length }"
                    type="button"
                    title="Show every deadline"
                    @click="store.deadlineFilter = []"
                  >
                    Any deadline
                  </button>
                  <button
                    v-for="option in visibleDeadlineFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.deadlineFilter.includes(option.value) }"
                    :aria-pressed="store.deadlineFilter.includes(option.value)"
                    type="button"
                    :title="`Show ${option.label.toLowerCase()} tasks`"
                    @click="store.toggleDeadlineFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleDeadlineFilters.length" class="faint task-filter-empty">
                  No deadlines match "{{ filterSearch.deadline }}".
                </p>
              </div>

              <div class="task-filter-facet">
                <label class="task-filter-search">
                  <span class="filter-label">State</span>
                  <input
                    v-model="filterSearch.state"
                    type="search"
                    class="input task-option-search"
                    placeholder="Find a state…"
                    aria-label="Search state options"
                  />
                </label>
                <div class="pill-group block" role="group" aria-label="Filter by state">
                  <button
                    class="tag-filter"
                    :class="{ active: !store.stateFilter.length }"
                    type="button"
                    title="Show every state"
                    @click="store.stateFilter = []"
                  >
                    Any state
                  </button>
                  <button
                    v-for="option in visibleStateFilters"
                    :key="option.value"
                    class="tag-filter"
                    :class="{ active: store.stateFilter.includes(option.value) }"
                    :aria-pressed="store.stateFilter.includes(option.value)"
                    type="button"
                    :title="`Show ${option.label.toLowerCase()} tasks`"
                    @click="store.toggleStateFilter(option.value)"
                  >
                    {{ option.label }} <span class="count">{{ option.count }}</span>
                  </button>
                </div>
                <p v-if="!visibleStateFilters.length" class="faint task-filter-empty">
                  No states match "{{ filterSearch.state }}".
                </p>
              </div>
            </div>
          </div>

          <div class="task-popover-footer">
            <button class="btn sm ghost" type="button" :disabled="!activeFilterCount" @click="clearTaskFilters">
              Clear filters
            </button>
            <button class="btn sm primary" type="button" @click="filtersOpen = false">Done</button>
          </div>
        </div>
      </div>

      <div ref="displayRoot" class="task-popover-wrap">
        <button
          class="btn sm"
          type="button"
          aria-haspopup="true"
          :aria-expanded="displayOpen ? 'true' : 'false'"
          @click="toggleDisplay"
        >
          Display
        </button>
        <div v-if="displayOpen" class="task-popover task-display-popover" role="dialog" aria-label="Display options">
          <div class="task-popover-head">
            <h2>Display</h2>
          </div>

          <div class="task-display-body">
            <div class="task-popover-section">
              <h2 class="task-popover-title">Layout</h2>
              <div class="task-display-fields">
                <label class="task-display-field">
                  <span class="filter-label">Group by</span>
                  <select
                    :value="store.groupBy"
                    class="select group-select"
                    aria-label="Group tasks by"
                    @change="store.setGroupBy($event.target.value)"
                  >
                    <option v-for="option in TASK_GROUPINGS" :key="option.value" :value="option.value">
                      {{ option.label }}
                    </option>
                  </select>
                </label>
                <label class="task-display-field">
                  <span class="filter-label">Sub group by</span>
                  <select
                    :value="store.subGroupBy"
                    class="select group-select"
                    aria-label="Sub group tasks by"
                    @change="store.setSubGroupBy($event.target.value)"
                  >
                    <option
                      v-for="option in TASK_GROUPINGS"
                      :key="option.value"
                      :value="option.value"
                      :disabled="!!option.value && option.value === store.groupBy"
                    >
                      {{ option.label }}
                    </option>
                  </select>
                </label>
                <div class="task-display-field">
                  <span class="filter-label">Sort by</span>
                  <div class="task-sort-row">
                    <select
                      :value="store.taskSortBy"
                      class="select group-select"
                      aria-label="Sort tasks by"
                      @change="store.setTaskSortBy($event.target.value)"
                    >
                      <option v-for="option in TASK_SORTS" :key="option.value" :value="option.value">
                        {{ option.label }}
                      </option>
                    </select>
                    <button
                      class="btn sort-dir"
                      type="button"
                      :title="
                        store.taskSortDir === 'asc'
                          ? 'Sorted ascending, click to reverse'
                          : 'Sorted descending, click to reverse'
                      "
                      :aria-label="store.taskSortDir === 'asc' ? 'Sort descending' : 'Sort ascending'"
                      @click="store.toggleTaskSortDir()"
                    >
                      {{ store.taskSortDir === 'asc' ? '↑ Asc' : '↓ Desc' }}
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div class="task-popover-section">
              <div class="task-popover-section-head">
                <h2 class="task-popover-title">Columns</h2>
                <span class="faint">Drag to reorder</span>
              </div>
              <div ref="columnListEl" class="task-column-list" :class="{ dragging: dragColumnId }">
                <div
                  v-for="column in taskColumnOptions"
                  :key="column.id"
                  class="task-column-option"
                  :class="{ lifted: column.id === dragColumnId }"
                  :data-task-column-id="column.id"
                >
                  <button
                    class="task-column-grip"
                    type="button"
                    title="Drag to reorder column"
                    :aria-label="`Drag ${column.label} to reorder`"
                    @pointerdown="startColumnDrag(column, $event)"
                  >
                    ⋮⋮
                  </button>
                  <label>
                    <input type="checkbox" :checked="column.visible" @change="store.toggleTaskColumn(column.id)" />
                    <span>{{ column.label }}</span>
                  </label>
                </div>
              </div>
            </div>
          </div>

          <div class="task-popover-footer">
            <button class="btn sm ghost" type="button" @click="store.resetTaskColumns()">Reset columns</button>
            <button class="btn sm primary" type="button" @click="displayOpen = false">Done</button>
          </div>
        </div>
      </div>
    </div>

    <div class="task-views-bar" role="group" aria-label="Task views">
      <div class="pill-group task-views-tabs">
        <button
          type="button"
          :class="{ active: !store.activeTaskViewId }"
          :aria-pressed="!store.activeTaskViewId ? 'true' : 'false'"
          @click="selectView('')"
        >
          All tasks
        </button>
        <button
          v-for="view in store.taskViews"
          :key="view.id"
          type="button"
          :class="{ active: store.activeTaskViewId === view.id }"
          :aria-pressed="store.activeTaskViewId === view.id ? 'true' : 'false'"
          @click="selectView(view.id)"
        >
          {{ view.name }}
        </button>
      </div>
      <div class="task-view-actions">
        <span v-if="store.activeTaskView && store.taskViewDirty" class="faint task-view-dirty">Unsaved changes</span>
        <button v-if="store.activeTaskView && store.taskViewDirty" class="btn sm" type="button" @click="saveActiveView">
          Save
        </button>
        <button
          v-if="store.activeTaskView && store.taskViewDirty"
          class="btn sm ghost"
          type="button"
          @click="revertActiveView"
        >
          Revert
        </button>
        <button class="btn sm ghost" type="button" @click="openCreateViewForm">Save as view</button>
        <button v-if="store.activeTaskView" class="btn sm ghost" type="button" @click="openRenameViewForm">
          Rename
        </button>
        <button v-if="store.activeTaskView" class="btn sm danger" type="button" @click="deleteActiveView">
          Delete view
        </button>
      </div>
      <form v-if="viewFormMode" class="task-view-form" @submit.prevent="submitViewForm">
        <input
          ref="viewNameInput"
          v-model="viewName"
          class="input"
          type="text"
          maxlength="80"
          :placeholder="viewFormMode === 'rename' ? 'New view name' : 'View name'"
          aria-label="View name"
        />
        <button class="btn sm primary" type="submit" :disabled="!viewName.trim() || viewSaving">
          {{ viewSaving ? 'Saving…' : viewFormMode === 'rename' ? 'Rename view' : 'Save view' }}
        </button>
        <button class="btn sm ghost" type="button" :disabled="viewSaving" @click="cancelViewForm">Cancel</button>
      </form>
    </div>

    <section
      v-if="upcomingDeadlines.length && !store.statusFilter.length"
      class="panel deadline-panel"
      aria-label="Upcoming deadlines"
    >
      <div class="panel-head">
        <h2>Upcoming deadlines</h2>
        <label class="faint deadline-window">
          Within
          <select
            v-model.number="store.deadlineWindow"
            class="select deadline-window-select"
            aria-label="Deadline window"
          >
            <option v-for="days in TASK_VIEW_DEADLINE_WINDOWS" :key="days" :value="days">
              {{ days }} {{ days === 1 ? 'day' : 'days' }}
            </option>
          </select>
        </label>
      </div>
      <TaskCard
        v-for="p in upcomingDeadlines"
        :key="p.id"
        class="deadline-row"
        :task="p"
        :show-status="false"
        :show-priority="false"
        :show-people="false"
        :show-deadline-time="true"
        :show-age="false"
        :show-next-item="false"
        :show-tags="false"
      />
    </section>

    <div v-if="visible.length && selected.length" class="panel bulk-bar" aria-label="Bulk edit">
      <div class="row" style="gap: 10px">
        <label class="bulk-count">
          <input type="checkbox" :checked="allSelected" aria-label="Select every shown task" @change="toggleAll" />
          {{ selected.length }} selected
        </label>
        <StatusSelect
          v-model="bulkStatus"
          class="bulk-status"
          variant="field"
          :project-id="bulkProject"
          placeholder="Set status…"
          title="Set the status of the selected tasks"
        />
        <PrioritySelect
          v-model="bulkPriority"
          class="bulk-status bulk-priority"
          variant="field"
          placeholder="Set priority…"
          title="Set the priority of the selected tasks"
        />
        <SearchSelect
          v-model="bulkProject"
          class="bulk-status bulk-project"
          variant="field"
          drawer
          :options="bulkProjectOptions"
          :sort="false"
          placeholder="Set project…"
          title="Set the project of the selected tasks"
        />
        <TagInput v-model="addTags" :suggestions="store.tags" placeholder="+ Add tag" />
        <TagInput v-model="removeTags" :suggestions="store.tags" placeholder="+ remove tag" />
        <button class="btn primary sm" type="button" :disabled="!canApply || applying || deleting" @click="applyBulk">
          {{ applying ? 'Applying…' : 'Apply' }}
        </button>
        <button
          class="btn sm ghost"
          type="button"
          :disabled="
            deleting ||
            (!selected.length &&
              !bulkStatus &&
              bulkPriority === '' &&
              !bulkProject &&
              !addTags.length &&
              !removeTags.length)
          "
          @click="resetBulk"
        >
          Clear
        </button>
        <button
          class="btn sm danger bulk-delete"
          type="button"
          title="Delete the selected tasks"
          :disabled="deleting"
          @click="deleteSelected"
        >
          {{ deleting ? 'Deleting…' : 'Delete' }}
        </button>
      </div>
    </div>

    <template v-if="visible.length">
      <section class="panel">
        <div class="task-table-wrap">
          <table class="task-table">
            <thead>
              <tr>
                <th class="task-col-select"></th>
                <th v-for="column in visibleTaskColumns" :key="column" :class="`task-col-${column}`">
                  {{ columnLabel(column) }}
                </th>
              </tr>
            </thead>
            <tbody v-for="group in sections" :key="group.key">
              <tr v-if="group.label" class="task-group-row">
                <th class="task-group-head" :colspan="visibleTaskColumns.length + 1">
                  <span class="task-group-name">{{ group.label }}</span>
                  <span class="faint task-group-count">{{ group.tasks.length }}</span>
                </th>
              </tr>
              <template v-if="group.subgroups">
                <template v-for="subgroup in group.subgroups" :key="`${group.key}-${subgroup.key}`">
                  <tr v-if="subgroup.label" class="task-subgroup-row">
                    <th class="task-subgroup-head" :colspan="visibleTaskColumns.length + 1">
                      <span class="task-subgroup-name">{{ subgroup.label }}</span>
                      <span class="faint task-subgroup-count">{{ subgroup.tasks.length }}</span>
                    </th>
                  </tr>
                  <TaskRow
                    v-for="p in subgroup.tasks"
                    :key="p.id"
                    :task="p"
                    :columns="visibleTaskColumns"
                    :people="store.people"
                    :selected="selectedSet.has(p.id)"
                    @toggle="toggle"
                    @change-status="changeStatus"
                    @change-priority="changePriority"
                  />
                </template>
              </template>
              <template v-else>
                <TaskRow
                  v-for="p in group.tasks"
                  :key="p.id"
                  :task="p"
                  :columns="visibleTaskColumns"
                  :people="store.people"
                  :selected="selectedSet.has(p.id)"
                  @toggle="toggle"
                  @change-status="changeStatus"
                  @change-priority="changePriority"
                />
              </template>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <section v-else class="panel">
      <template v-if="store.statusFilter.length">
        <h2 v-if="store.statusFilter.length === 1" style="margin-bottom: 8px">
          No {{ pageStatusLabel(store.statusFilter[0]).toLowerCase() }} tasks
        </h2>
        <h2 v-else style="margin-bottom: 8px">No tasks in the selected statuses</h2>
        <p class="muted">
          <template v-if="store.statusFilter.length === 1">
            No task is currently {{ pageStatusLabel(store.statusFilter[0]).toLowerCase() }}.
          </template>
          <template v-else>No task is in any of the selected statuses.</template>
          <button class="btn sm ghost" @click="clearTaskFilters">Clear filter</button>
        </p>
      </template>
      <template v-else-if="store.tagFilter.length">
        <h2 v-if="store.tagFilter.length === 1" style="margin-bottom: 8px">
          Nothing tagged "{{ store.tagFilter[0] }}"
        </h2>
        <h2 v-else style="margin-bottom: 8px">Nothing tagged with the selected tags</h2>
        <p class="muted">
          <template v-if="store.tagFilter.length === 1">No in-flight task carries this tag.</template>
          <template v-else>No in-flight task carries any of the selected tags.</template>
          <button class="btn sm ghost" @click="clearTaskFilters">Clear filter</button>
        </p>
      </template>
      <template v-else-if="store.personFilter.length">
        <h2 v-if="store.personFilter.length === 1" style="margin-bottom: 8px">
          Nothing linked to "{{ personFilterName || 'this person' }}"
        </h2>
        <h2 v-else style="margin-bottom: 8px">Nothing linked to the selected people</h2>
        <p class="muted">
          <template v-if="store.personFilter.length === 1"> No in-flight task is linked to this person. </template>
          <template v-else>No in-flight task is linked to any of the selected people.</template>
          <button class="btn sm ghost" @click="clearTaskFilters">Clear filter</button>
        </p>
      </template>
      <template v-else-if="store.projectFilter.length">
        <h2 v-if="store.projectFilter.length === 1" style="margin-bottom: 8px">
          No tasks in "{{ store.projects.find((p) => p.id === store.projectFilter[0])?.name || 'this project' }}"
        </h2>
        <h2 v-else style="margin-bottom: 8px">No tasks in the selected projects</h2>
        <p class="muted">
          No in-flight task belongs to this project.
          <button class="btn sm ghost" @click="clearTaskFilters">Clear filter</button>
        </p>
      </template>
      <template v-else-if="hasExtraFilter">
        <h2 style="margin-bottom: 8px">No matching tasks</h2>
        <p class="muted">
          No in-flight task matches the current filters.
          <button class="btn sm ghost" @click="clearTaskFilters">Clear filters</button>
        </p>
      </template>
      <template v-else>
        <h2 style="margin-bottom: 8px">Get started</h2>
        <ol class="muted" style="padding-left: 18px; line-height: 1.9">
          <li>Create a task (the <strong>+</strong> in the sidebar).</li>
          <li>Associate the relevant Slack thread, GitHub issue/PR, or Drive doc.</li>
          <li>Add a repository in <router-link to="/settings">Settings</router-link>, then spin up a worktree.</li>
          <li>Hit <strong>Refresh with agent</strong> to get a current summary and proposed checklist items.</li>
          <li>Run an agent to make progress; the transcript streams live.</li>
        </ol>
      </template>
    </section>
  </div>
</template>
