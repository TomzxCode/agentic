// The task statuses the UI renders before and after the settings load. The
// backend owns the same defaults; this copy keeps the first paint (and tests)
// working without a settings read.

export const DEFAULT_TASK_STATUSES = [
  { value: 'open', label: 'Open', emoji: '⚪', closed: false },
  { value: 'in_progress', label: 'In progress', emoji: '🔵', closed: false },
  { value: 'in_review', label: 'In review', emoji: '👀', closed: false },
  { value: 'rework', label: 'Rework', emoji: '🔁', closed: false },
  { value: 'blocked_on_human', label: 'Blocked on human', emoji: '🙋', closed: false },
  { value: 'blocked_on_dependencies', label: 'Blocked on dependencies', emoji: '⛓️', closed: false },
  { value: 'merging', label: 'Merging', emoji: '🔀', closed: false },
  { value: 'done', label: 'Done', emoji: '✅', closed: true },
  { value: 'cancelled', label: 'Cancelled', emoji: '🚫', closed: true },
  { value: 'archived', label: 'Archived', emoji: '📦', closed: true }
]

export const REQUIRED_STATUS_VALUES = ['done', 'archived']

export function defaultTaskStatuses() {
  return DEFAULT_TASK_STATUSES.map((status) => ({ ...status }))
}

// Parse the stored JSON list. An absent, malformed, or partial value falls back
// to the defaults rather than leaving the app without status options.
export function parseTaskStatuses(raw) {
  if (Array.isArray(raw)) return normalize(raw)
  if (typeof raw !== 'string' || !raw.trim()) return defaultTaskStatuses()
  try {
    const data = JSON.parse(raw)
    return Array.isArray(data) ? normalize(data) : defaultTaskStatuses()
  } catch {
    return defaultTaskStatuses()
  }
}

function normalize(rows) {
  const statuses = []
  const seen = new Set()
  for (const row of rows) {
    if (!row || typeof row !== 'object') continue
    const value = String(row.value || '').trim()
    const label = String(row.label || '').trim()
    if (!/^[a-z0-9][a-z0-9_]*$/.test(value) || !label || seen.has(value)) continue
    seen.add(value)
    statuses.push({
      value,
      label,
      emoji: String(row.emoji || '').trim(),
      closed: Boolean(row.closed) || REQUIRED_STATUS_VALUES.includes(value)
    })
  }
  if (!statuses.length) return defaultTaskStatuses()
  return statuses
}

export function statusEntry(statuses, value) {
  return (statuses || []).find((status) => status.value === value) || null
}

export function statusValueFromLabel(label) {
  const value = String(label || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
  return value || 'status'
}

export function uniqueStatusValue(base, statuses) {
  const used = new Set((statuses || []).map((status) => status.value))
  if (!used.has(base)) return base
  let index = 2
  while (used.has(`${base}_${index}`)) index += 1
  return `${base}_${index}`
}
