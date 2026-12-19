import { describe, expect, it } from 'vitest'
import { TASK_SORTS, sortTasks } from '../taskSort'

const task = (over) => ({ id: over.id, status: 'open', priority: 2, title: over.id, ...over })

describe('sortTasks', () => {
  it('lists the sortable fields', () => {
    expect(TASK_SORTS.map((option) => option.value)).toEqual([
      'updated',
      'created',
      'priority',
      'status',
      'deadline',
      'title'
    ])
  })

  it('sorts by updated newest first by default, with missing dates last', () => {
    const tasks = [
      task({ id: 'old', updated_at: '2026-01-01T00:00:00Z' }),
      task({ id: 'none', updated_at: null }),
      task({ id: 'new', updated_at: '2026-01-03T00:00:00Z' })
    ]
    expect(sortTasks(tasks).map((t) => t.id)).toEqual(['new', 'old', 'none'])
    expect(sortTasks(tasks, 'updated', 'asc').map((t) => t.id)).toEqual(['old', 'new', 'none'])
  })

  it('sorts by created date', () => {
    const tasks = [
      task({ id: 'a', created_at: '2026-01-02T00:00:00Z' }),
      task({ id: 'b', created_at: '2026-01-01T00:00:00Z' })
    ]
    expect(sortTasks(tasks, 'created', 'asc').map((t) => t.id)).toEqual(['b', 'a'])
    expect(sortTasks(tasks, 'created', 'desc').map((t) => t.id)).toEqual(['a', 'b'])
  })

  it('sorts by priority, urgent first when descending', () => {
    const tasks = [task({ id: 'low', priority: 0 }), task({ id: 'urgent', priority: 3 }), task({ id: 'high' })]
    expect(sortTasks(tasks, 'priority', 'desc').map((t) => t.id)).toEqual(['urgent', 'high', 'low'])
    expect(sortTasks(tasks, 'priority', 'asc').map((t) => t.id)).toEqual(['low', 'high', 'urgent'])
  })

  it('sorts by status in the configured status order', () => {
    const statuses = [
      { value: 'open', label: 'Open', emoji: '', closed: false },
      { value: 'doing', label: 'Doing', emoji: '', closed: false },
      { value: 'done', label: 'Done', emoji: '', closed: true }
    ]
    const tasks = [
      task({ id: 'done', status: 'done' }),
      task({ id: 'open', status: 'open' }),
      task({ id: 'doing', status: 'doing' }),
      task({ id: 'unknown', status: 'other' })
    ]
    expect(sortTasks(tasks, 'status', 'asc', { statuses }).map((t) => t.id)).toEqual([
      'open',
      'doing',
      'done',
      'unknown'
    ])
    expect(sortTasks(tasks, 'status', 'desc', { statuses }).map((t) => t.id)).toEqual([
      'unknown',
      'done',
      'doing',
      'open'
    ])
  })

  it('sorts by deadline soonest first and keeps tasks without one last both ways', () => {
    const tasks = [
      task({ id: 'later', deadline: '2026-02-01T00:00:00Z' }),
      task({ id: 'none', deadline: null }),
      task({ id: 'sooner', deadline: '2026-01-15T00:00:00Z' })
    ]
    expect(sortTasks(tasks, 'deadline', 'asc').map((t) => t.id)).toEqual(['sooner', 'later', 'none'])
    expect(sortTasks(tasks, 'deadline', 'desc').map((t) => t.id)).toEqual(['later', 'sooner', 'none'])
  })

  it('sorts by title alphabetically', () => {
    const tasks = [
      task({ id: 'b', title: 'Beta' }),
      task({ id: 'a', title: 'alpha' }),
      task({ id: 'c', title: 'Gamma' })
    ]
    expect(sortTasks(tasks, 'title', 'asc').map((t) => t.title)).toEqual(['alpha', 'Beta', 'Gamma'])
    expect(sortTasks(tasks, 'title', 'desc').map((t) => t.title)).toEqual(['Gamma', 'Beta', 'alpha'])
  })

  it('falls back to updated descending for an unknown field or direction', () => {
    const tasks = [
      task({ id: 'old', updated_at: '2026-01-01T00:00:00Z' }),
      task({ id: 'new', updated_at: '2026-01-03T00:00:00Z' })
    ]
    expect(sortTasks(tasks, 'bogus', 'sideways').map((t) => t.id)).toEqual(['new', 'old'])
  })
})
