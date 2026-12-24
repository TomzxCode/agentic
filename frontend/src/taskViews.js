// Pure helpers for saved task list views. A view is the full task list
// presentation: filters, grouping, sorting, columns, and the deadline window.
// The store captures and applies these shapes; the API stores them as JSON.

import { normalizeTaskColumns } from './taskColumns'

export const TASK_VIEW_DEADLINE_WINDOWS = [1, 3, 7, 14, 30]
export const DEFAULT_TASK_VIEW_DEADLINE_WINDOW = 7

const GROUPING_VALUES = new Set(['', 'status', 'priority', 'person', 'tag', 'repository', 'project'])
const SORT_VALUES = new Set(['updated', 'created', 'priority', 'status', 'deadline', 'title'])

const FILTER_LIST_KEYS = [
  'tags',
  'people',
  'statuses',
  'priorities',
  'repositories',
  'projects',
  'harnesses',
  'models',
  'requesters',
  'deadlines',
  'states'
]

function cleanList(values) {
  if (!Array.isArray(values)) return []
  const out = []
  const seen = new Set()
  for (const value of values) {
    if (value === null || value === undefined) continue
    const text = String(value).trim()
    if (!text || seen.has(text)) continue
    seen.add(text)
    out.push(text)
  }
  return out
}

function cleanFilters(filters) {
  const raw = filters && typeof filters === 'object' ? filters : {}
  const result = { search: String(raw.search ?? raw.searchFilter ?? '').trim() }
  for (const key of FILTER_LIST_KEYS) result[key] = cleanList(raw[key])
  return result
}

function cleanDeadlineWindow(value) {
  const days = Number(value)
  if (TASK_VIEW_DEADLINE_WINDOWS.includes(days)) return days
  if (Number.isInteger(days) && days > 0 && days <= 365) return days
  return DEFAULT_TASK_VIEW_DEADLINE_WINDOW
}

export function normalizeTaskViewConfig(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  const groupBy = GROUPING_VALUES.has(source.group_by) ? source.group_by : ''
  let subGroupBy = GROUPING_VALUES.has(source.sub_group_by) ? source.sub_group_by : ''
  if (subGroupBy === groupBy) subGroupBy = ''
  const sortBy = SORT_VALUES.has(source.sort_by) ? source.sort_by : 'updated'
  const sortDir = source.sort_dir === 'asc' ? 'asc' : 'desc'
  return {
    filters: cleanFilters(source.filters),
    group_by: groupBy,
    sub_group_by: subGroupBy,
    sort_by: sortBy,
    sort_dir: sortDir,
    columns: normalizeTaskColumns(source.columns).map((column) => ({
      id: column.id,
      visible: column.visible
    })),
    deadline_window: cleanDeadlineWindow(source.deadline_window)
  }
}

// Build the canonical view config from the store's current task list fields.
export function captureTaskViewConfig(state) {
  const source = state || {}
  return normalizeTaskViewConfig({
    filters: {
      search: source.searchFilter,
      tags: source.tagFilter,
      people: source.personFilter,
      statuses: source.statusFilter,
      priorities: source.priorityFilter,
      repositories: source.repositoryFilter,
      projects: source.projectFilter,
      harnesses: source.harnessFilter,
      models: source.modelFilter,
      requesters: source.requesterFilter,
      deadlines: source.deadlineFilter,
      states: source.stateFilter
    },
    group_by: source.groupBy,
    sub_group_by: source.subGroupBy,
    sort_by: source.taskSortBy,
    sort_dir: source.taskSortDir,
    columns: source.taskColumns,
    deadline_window: source.deadlineWindow
  })
}

export function sameTaskViewConfig(a, b) {
  return JSON.stringify(normalizeTaskViewConfig(a)) === JSON.stringify(normalizeTaskViewConfig(b))
}
