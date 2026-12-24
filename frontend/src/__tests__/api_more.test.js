import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, openRunStream, openStackStream, openTaskStream } from '../api'

function mockFetch({ status = 200, body = '' } = {}) {
  const res = {
    status,
    ok: status >= 200 && status < 300,
    statusText: 'OK',
    text: () => Promise.resolve(body)
  }
  global.fetch = vi.fn().mockResolvedValue(res)
  return global.fetch
}

afterEach(() => {
  delete global.fetch
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('api endpoints', () => {
  it('issues a request for every method', async () => {
    const fetchMock = mockFetch({ body: '{}' })
    await api.tasks.get('t1')
    await api.tasks.update('t1', { title: 'x' })
    await api.tasks.timeline('t1')
    await api.tasks.associate('t1', { item_id: 'i1' })
    await api.tasks.unassociate('t1', 'i1')
    await api.gantt.get()
    await api.items.create({ url: 'u' })
    await api.items.update('i1', { title: 'x' })
    await api.items.refresh('i1')
    await api.items.remove('i1')
    await api.repositories.list()
    await api.repositories.create({ path: '/p' })
    await api.repositories.createBulk(['/a', '/b'])
    await api.repositories.remove('r1')
    await api.schedules.list()
    await api.schedules.get('s1')
    await api.schedules.create({ name: 'n', command: 'c', schedule: '0 9 * * *' })
    await api.schedules.update('s1', { enabled: false })
    await api.schedules.remove('s1')
    await api.schedules.run('s1')
    await api.schedules.runs('s1')
    await api.schedules.executions()
    await api.schedules.preview('0 9 * * *', 'UTC')
    await api.github.issue('https://github.com/o/r/issues/1')
    await api.github.issues({ repository_id: 'r1' })
    await api.harnesses.list()
    await api.harnesses.full()
    await api.harnesses.create({ name: 'n' })
    await api.harnesses.update('h1', { name: 'n' })
    await api.harnesses.remove('h1')
    await api.settings.get()
    await api.settings.update({ openchamber_url: 'x' })
    await api.inbox.get()
    await api.worktrees.list('t1')
    await api.worktrees.create('t1', {})
    await api.worktrees.remove('t1', 'w1')
    await api.runs.list('t1')
    await api.runs.create('t1', { prompt: 'p' })
    await api.runs.refreshContext('t1')
    await api.runs.context('t1')
    await api.runs.get('r1')
    await api.runs.events('r1')
    await api.runs.cancel('r1')
    expect(fetchMock).toHaveBeenCalledTimes(43)
  })

  it('issues task view requests', async () => {
    const fetchMock = mockFetch({ body: '{}' })
    await api.taskViews.list()
    await api.taskViews.get('v1')
    await api.taskViews.create({ name: 'Mine', config: {} })
    await api.taskViews.update('v1', { name: 'Renamed' })
    await api.taskViews.remove('v1')
    expect(fetchMock.mock.calls.map(([url, options]) => [options.method, url])).toEqual([
      ['GET', '/api/task-views'],
      ['GET', '/api/task-views/v1'],
      ['POST', '/api/task-views'],
      ['PATCH', '/api/task-views/v1'],
      ['DELETE', '/api/task-views/v1']
    ])
  })

  it('adds include_done to the gantt query when asked', async () => {
    const fetchMock = mockFetch({ body: '[]' })
    await api.gantt.get({ includeDone: true })
    expect(fetchMock).toHaveBeenCalledWith('/api/gantt?include_done=true', expect.anything())
  })

  it('URL-encodes the github issue url', async () => {
    const fetchMock = mockFetch({ body: '{}' })
    await api.github.issue('https://github.com/o/r/issues/1')
    expect(fetchMock.mock.calls[0][0]).toContain('/api/github/issue?url=')
  })

  it('sends the page visit range as start and end', async () => {
    const fetchMock = mockFetch({ body: '{}' })
    await api.pageVisits.visits({ start: '2026-10-28T00:00:00.000Z', end: '2026-10-29T00:00:00.000Z' })
    const url = fetchMock.mock.calls[0][0]
    expect(url).toContain('/api/page-visits/visits?')
    expect(url).toContain('start=2026-10-28T00%3A00%3A00.000Z')
    expect(url).toContain('end=2026-10-29T00%3A00%3A00.000Z')
  })

  it('falls back to statusText when there is no error detail', async () => {
    global.fetch = vi.fn().mockResolvedValue({
      status: 500,
      ok: false,
      statusText: 'Server Error',
      text: () => Promise.resolve('')
    })
    await expect(api.health()).rejects.toThrow('Server Error')
  })

  it('parses an empty body as null', async () => {
    mockFetch({ body: '' })
    await expect(api.health()).resolves.toBeNull()
  })
})

class FakeEventSource {
  static instances = []

  constructor(url) {
    this.url = url
    this.closed = false
    FakeEventSource.instances.push(this)
  }

  close() {
    this.closed = true
  }
}

function lastEventSource() {
  return FakeEventSource.instances[FakeEventSource.instances.length - 1]
}

describe('openRunStream', () => {
  it('delivers events and closes when the run finishes', () => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    const events = []
    const onClose = vi.fn()
    const close = openRunStream('r1', (e) => events.push(e), onClose)

    const source = lastEventSource()
    expect(source.url).toBe('/api/runs/r1/stream')

    source.onmessage({ data: JSON.stringify({ type: 'message', text: 'hi' }) })
    expect(events).toHaveLength(1)
    expect(source.closed).toBe(false)

    source.onmessage({ data: JSON.stringify({ type: 'run_finished' }) })
    expect(source.closed).toBe(true)
    expect(onClose).toHaveBeenCalled()

    close()
    expect(source.closed).toBe(true)
  })

  it('ignores bad payloads and closes on error', () => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const onClose = vi.fn()
    openRunStream('r2', () => {}, onClose)

    const source = lastEventSource()
    source.onmessage({ data: 'not json' })
    expect(warn).toHaveBeenCalled()

    source.onerror()
    expect(source.closed).toBe(true)
    expect(onClose).toHaveBeenCalled()
  })
})

describe('openTaskStream', () => {
  it('forwards parsed events and tolerates bad ones', () => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const events = []
    const close = openTaskStream('t1', (e) => events.push(e))

    const source = lastEventSource()
    expect(source.url).toBe('/api/tasks/t1/stream')
    source.onmessage({ data: JSON.stringify({ action: 'updated' }) })
    expect(events).toEqual([{ action: 'updated' }])

    source.onmessage({ data: 'bad' })
    expect(warn).toHaveBeenCalled()

    close()
    expect(source.closed).toBe(true)
  })
})

describe('openStackStream', () => {
  it('forwards each pushed stack and closes on demand', () => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const stacks = []
    const close = openStackStream((entries) => stacks.push(entries))

    const source = lastEventSource()
    expect(source.url).toBe('/api/stack/stream')
    source.onmessage({ data: JSON.stringify([{ id: 's1', position: 0 }]) })
    expect(stacks).toEqual([[{ id: 's1', position: 0 }]])

    source.onmessage({ data: 'bad' })
    expect(warn).toHaveBeenCalled()

    close()
    expect(source.closed).toBe(true)
  })
})
