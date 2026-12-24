import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, openStackStream } from '../api'

function mockFetch({ status = 200, body = '' } = {}) {
  const res = {
    status,
    ok: status >= 200 && status < 300,
    statusText: 'OK',
    text: () => Promise.resolve(body),
    headers: { get: () => null }
  }
  global.fetch = vi.fn().mockResolvedValue(res)
  return global.fetch
}

afterEach(() => {
  delete global.fetch
  vi.unstubAllGlobals()
})

describe('api auth requests', () => {
  it('sends credentials on every request', async () => {
    const fetchMock = mockFetch({ body: '{}' })
    await api.tasks.list()
    expect(fetchMock).toHaveBeenCalledWith('/api/tasks', expect.objectContaining({ credentials: 'include' }))
  })

  it('builds the Google login URL with an encoded return path', () => {
    expect(api.auth.loginUrl('/task/t1?x=1')).toBe('/api/auth/login?next=%2Ftask%2Ft1%3Fx%3D1')
    expect(api.auth.loginUrl()).toBe('/api/auth/login?next=%2F')
  })

  it('reads auth status and posts logout', async () => {
    const fetchMock = mockFetch({ body: '{"auth_enabled":true,"authenticated":false}' })
    await expect(api.auth.status()).resolves.toEqual({ auth_enabled: true, authenticated: false })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/status')

    const logoutFetch = mockFetch({ status: 204 })
    await expect(api.auth.logout()).resolves.toBeNull()
    expect(logoutFetch).toHaveBeenCalledWith(
      '/api/auth/logout',
      expect.objectContaining({ method: 'POST', credentials: 'include' })
    )
  })

  it('dispatches an unauthorized event on a 401 response', async () => {
    mockFetch({ status: 401, body: '{"detail":"Authentication required"}' })
    const listener = vi.fn()
    window.addEventListener('agentic:unauthorized', listener)
    await expect(api.tasks.list()).rejects.toThrow('Authentication required')
    expect(listener).toHaveBeenCalledTimes(1)
    window.removeEventListener('agentic:unauthorized', listener)
  })

  it('asks EventSource connections to send credentials', () => {
    const instances = []
    class FakeEventSource {
      constructor(url, options) {
        this.url = url
        this.options = options
        instances.push(this)
      }
      close() {}
    }
    vi.stubGlobal('EventSource', FakeEventSource)
    const close = openStackStream(() => {})
    expect(instances[0].options).toEqual({ withCredentials: true })
    close()
  })
})
