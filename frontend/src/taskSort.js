// Sorting for the tasks list. Pure: the view hands it the already-filtered
// tasks plus the configured statuses for status order, so no request is
// involved.

import { defaultTaskStatuses } from './statuses'

// The fields the tasks list can be sorted by. Updated newest first is the
// default, matching the order the API returns.
export const TASK_SORTS = [
  { value: 'updated', label: 'Updated' },
  { value: 'created', label: 'Created' },
  { value: 'priority', label: 'Priority' },
  { value: 'status', label: 'Status' },
  { value: 'deadline', label: 'Deadline' },
  { value: 'title', label: 'Title' }
]

function missing(value) {
  return value === null || value === undefined || value === '' || Number.isNaN(value)
}

// Compare values in one direction, keeping an empty value last whichever way
// the list is sorted so tasks without a deadline never lead the list.
function compare(a, b, direction) {
  const aMissing = missing(a)
  const bMissing = missing(b)
  if (aMissing && bMissing) return 0
  if (aMissing) return 1
  if (bMissing) return -1
  const base = typeof a === 'string' ? a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' }) : a - b
  return direction === 'asc' ? base : -base
}

function timeValue(iso) {
  if (!iso) return null
  const at = new Date(iso).getTime()
  return Number.isNaN(at) ? null : at
}

function sortValue(task, by, statuses) {
  if (by === 'created') return timeValue(task.created_at)
  if (by === 'priority') return Number(task.priority ?? 2)
  if (by === 'deadline') return timeValue(task.deadline)
  if (by === 'title') return String(task.title || '')
  if (by === 'status') {
    const index = statuses.findIndex((status) => status.value === task.status)
    return index === -1 ? statuses.length : index
  }
  return timeValue(task.updated_at)
}

function normalizeDirection(dir) {
  return dir === 'asc' ? 'asc' : 'desc'
}

export function sortTasks(tasks, by = 'updated', dir = 'desc', { statuses = defaultTaskStatuses() } = {}) {
  const field = TASK_SORTS.some((option) => option.value === by) ? by : 'updated'
  const direction = normalizeDirection(dir)
  return [...(tasks || [])].sort((a, b) =>
    compare(sortValue(a, field, statuses), sortValue(b, field, statuses), direction)
  )
}
