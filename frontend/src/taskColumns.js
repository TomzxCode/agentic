// The fields a task row can show, in their default order. The tasks page's
// display options choose which of them are shown and in what order.

export const TASK_COLUMNS = [
  { id: 'status', label: 'Status' },
  { id: 'priority', label: 'Priority' },
  { id: 'title', label: 'Title' },
  { id: 'project', label: 'Project' },
  { id: 'executor', label: 'Executor' },
  { id: 'model', label: 'Model' },
  { id: 'people', label: 'People' },
  { id: 'deadline', label: 'Deadline' },
  { id: 'state', label: 'Waiting / snooze' },
  { id: 'age', label: 'Age' },
  { id: 'next', label: 'Next item' },
  { id: 'tags', label: 'Tags' }
]

export const DEFAULT_TASK_COLUMNS = TASK_COLUMNS.map((column) => column.id)

// Turn a stored column choice into a complete, known list: drop unknown ids,
// keep the saved order and visibility, and append any new columns visible.
export function normalizeTaskColumns(saved) {
  const known = new Map(TASK_COLUMNS.map((column) => [column.id, column]))
  const out = []
  const seen = new Set()
  if (Array.isArray(saved)) {
    for (const entry of saved) {
      const item = typeof entry === 'string' ? { id: entry, visible: true } : entry
      if (!item || !known.has(item.id) || seen.has(item.id)) continue
      seen.add(item.id)
      out.push({ id: item.id, visible: item.visible !== false })
    }
  }
  for (const column of TASK_COLUMNS) {
    if (!seen.has(column.id)) out.push({ id: column.id, visible: true })
  }
  return out
}
