import { describe, expect, it } from 'vitest'
import { TASK_COLUMNS } from '../taskColumns'
import { captureTaskViewConfig, normalizeTaskViewConfig, sameTaskViewConfig } from '../taskViews'

describe('normalizeTaskViewConfig', () => {
  it('fills defaults for missing or invalid fields', () => {
    expect(normalizeTaskViewConfig(null)).toEqual({
      filters: {
        search: '',
        tags: [],
        people: [],
        statuses: [],
        priorities: [],
        repositories: [],
        projects: [],
        harnesses: [],
        models: [],
        requesters: [],
        deadlines: [],
        states: []
      },
      group_by: '',
      sub_group_by: '',
      sort_by: 'updated',
      sort_dir: 'desc',
      columns: TASK_COLUMNS.map((column) => ({ id: column.id, visible: true })),
      deadline_window: 7
    })
    const fallback = normalizeTaskViewConfig({
      group_by: 'unknown',
      sub_group_by: 'also-unknown',
      sort_by: 'due',
      sort_dir: 'sideways',
      deadline_window: 0
    })
    expect(fallback.group_by).toBe('')
    expect(fallback.sub_group_by).toBe('')
    expect(fallback.sort_by).toBe('updated')
    expect(fallback.sort_dir).toBe('desc')
    expect(fallback.deadline_window).toBe(7)
  })

  it('cleans lists, clears a duplicate subgroup, and normalizes columns', () => {
    const config = normalizeTaskViewConfig({
      filters: {
        search: '  ingest ',
        tags: [' bug ', 'bug', '', null, 'ui'],
        people: ['p1', 'p2', 'p1'],
        priorities: [3, '3', 2]
      },
      group_by: 'status',
      sub_group_by: 'status',
      sort_by: 'title',
      sort_dir: 'asc',
      columns: [{ id: 'tags', visible: false }],
      deadline_window: 30
    })
    expect(config.filters.search).toBe('ingest')
    expect(config.filters.tags).toEqual(['bug', 'ui'])
    expect(config.filters.people).toEqual(['p1', 'p2'])
    expect(config.filters.priorities).toEqual(['3', '2'])
    expect(config.sub_group_by).toBe('')
    expect(config.sort_dir).toBe('asc')
    expect(config.columns[0]).toEqual({ id: 'tags', visible: false })
    expect(config.columns.map((column) => column.id)).toContain('title')
    expect(config.deadline_window).toBe(30)
  })
})

describe('captureTaskViewConfig', () => {
  it('maps the store field names onto the API config shape', () => {
    const config = captureTaskViewConfig({
      searchFilter: 'fix',
      tagFilter: ['bug'],
      personFilter: ['p1'],
      statusFilter: ['open'],
      priorityFilter: ['3'],
      repositoryFilter: ['r1'],
      projectFilter: ['proj1'],
      harnessFilter: ['h1'],
      modelFilter: ['zai/glm'],
      requesterFilter: ['p2'],
      deadlineFilter: ['overdue'],
      stateFilter: ['waiting'],
      groupBy: 'project',
      subGroupBy: 'priority',
      taskSortBy: 'deadline',
      taskSortDir: 'asc',
      taskColumns: [{ id: 'title', visible: true }],
      deadlineWindow: 14
    })
    expect(config.filters).toEqual({
      search: 'fix',
      tags: ['bug'],
      people: ['p1'],
      statuses: ['open'],
      priorities: ['3'],
      repositories: ['r1'],
      projects: ['proj1'],
      harnesses: ['h1'],
      models: ['zai/glm'],
      requesters: ['p2'],
      deadlines: ['overdue'],
      states: ['waiting']
    })
    expect(config.group_by).toBe('project')
    expect(config.sub_group_by).toBe('priority')
    expect(config.sort_by).toBe('deadline')
    expect(config.sort_dir).toBe('asc')
    expect(config.columns[0]).toEqual({ id: 'title', visible: true })
    expect(config.deadline_window).toBe(14)
  })
})

describe('sameTaskViewConfig', () => {
  it('compares normalized configurations', () => {
    const base = normalizeTaskViewConfig({ filters: { tags: [' bug '] }, sort_by: 'title' })
    expect(sameTaskViewConfig(base, { filters: { tags: ['bug'] }, sort_by: 'title' })).toBe(true)
    expect(sameTaskViewConfig(base, { filters: { tags: ['ui'] }, sort_by: 'title' })).toBe(false)
    expect(sameTaskViewConfig(base, { filters: { tags: ['bug'] }, sort_by: 'priority' })).toBe(false)
  })
})
