import { describe, expect, it } from 'vitest'
import {
  DEFAULT_TASK_STATUSES,
  parseTaskStatuses,
  statusEntry,
  statusValueFromLabel,
  uniqueStatusValue
} from '../statuses'

describe('parseTaskStatuses', () => {
  it('falls back to the defaults for an empty or broken value', () => {
    expect(parseTaskStatuses('')).toEqual(DEFAULT_TASK_STATUSES)
    expect(parseTaskStatuses('not json')).toEqual(DEFAULT_TASK_STATUSES)
    expect(parseTaskStatuses('{}')).toEqual(DEFAULT_TASK_STATUSES)
  })

  it('normalizes a configured list and forces the required statuses closed', () => {
    const statuses = parseTaskStatuses(
      JSON.stringify([
        { value: 'ready', label: 'Ready', emoji: '🟢', closed: false },
        { value: 'done', label: 'Finished', emoji: '✅', closed: false },
        { value: 'archived', label: 'Stored', emoji: '📦', closed: false }
      ])
    )
    expect(statuses.map((status) => status.value)).toEqual(['ready', 'done', 'archived'])
    expect(statusEntry(statuses, 'done').closed).toBe(true)
    expect(statusEntry(statuses, 'archived').closed).toBe(true)
    expect(statusEntry(statuses, 'ready').label).toBe('Ready')
  })

  it('drops malformed rows and keeps the rest', () => {
    const statuses = parseTaskStatuses(
      JSON.stringify([
        { value: 'Ready', label: 'Bad value' },
        { value: 'ready', label: 'Ready' },
        { value: 'ready', label: 'Duplicate' },
        { value: '', label: 'No value' }
      ])
    )
    expect(statuses.map((status) => status.value)).toEqual(['ready'])
  })
})

describe('status values', () => {
  it('derives a slug from a label', () => {
    expect(statusValueFromLabel('Waiting for deploy')).toBe('waiting_for_deploy')
    expect(statusValueFromLabel('  In review!  ')).toBe('in_review')
    expect(statusValueFromLabel('')).toBe('status')
  })

  it('makes a slug unique against the existing values', () => {
    const statuses = [{ value: 'ready' }, { value: 'ready_2' }]
    expect(uniqueStatusValue('ready', statuses)).toBe('ready_3')
    expect(uniqueStatusValue('done', statuses)).toBe('done')
  })
})
