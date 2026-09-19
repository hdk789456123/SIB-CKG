import { afterEach, describe, expect, it, vi } from 'vitest'

import { GET, POST } from '../route'

const routeContext = (path: string[]) => ({ params: Promise.resolve({ path }) })

describe('API proxy route', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it('injects the server-side backend API token while forwarding path and query', async () => {
    vi.stubEnv('BACKEND_URL', 'http://backend.test')
    vi.stubEnv('BACKEND_API_AUTH_TOKEN', 'server-secret')
    const fetchMock = vi.fn(async (_input: string | URL | Request, _init?: RequestInit) =>
      new Response('ok', { status: 200 }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const response = await GET(
      new Request('http://frontend.test/api/health?verbose=1'),
      routeContext(['health']),
    )

    expect(response.status).toBe(200)
    expect(fetchMock).toHaveBeenCalledWith(
      'http://backend.test/health?verbose=1',
      expect.objectContaining({ method: 'GET' }),
    )
    const headers = fetchMock.mock.calls[0][1]?.headers as Headers
    expect(headers.get('authorization')).toBe('Bearer server-secret')
  })

  it('preserves an explicit caller authorization header', async () => {
    vi.stubEnv('BACKEND_URL', 'http://backend.test')
    vi.stubEnv('BACKEND_API_AUTH_TOKEN', 'server-secret')
    const fetchMock = vi.fn(async (_input: string | URL | Request, _init?: RequestInit) =>
      new Response('ok', { status: 200 }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await POST(
      new Request('http://frontend.test/api/memory', {
        method: 'POST',
        headers: {
          authorization: 'Bearer caller-token',
          'content-type': 'application/json',
        },
        body: JSON.stringify({ content: 'x' }),
      }),
      routeContext(['memory']),
    )

    const headers = fetchMock.mock.calls[0][1]?.headers as Headers
    expect(headers.get('authorization')).toBe('Bearer caller-token')
    expect(headers.get('content-type')).toContain('application/json')
  })
})
