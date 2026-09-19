import type { NextRequest } from 'next/server'

export const runtime = 'nodejs'

type RouteContext = {
  params: Promise<{ path?: string[] }>
}

const HOP_BY_HOP_HEADERS = new Set([
  'connection',
  'content-length',
  'host',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailer',
  'transfer-encoding',
  'upgrade',
])

function backendBaseUrl(): string {
  return (process.env.BACKEND_URL ?? 'http://127.0.0.1:8000').replace(/\/+$/, '')
}

function backendAuthToken(): string {
  return (process.env.BACKEND_API_AUTH_TOKEN ?? process.env.API_AUTH_TOKEN ?? '').trim()
}

function buildBackendUrl(pathSegments: string[], search: string): string {
  const path = pathSegments.map(encodeURIComponent).join('/')
  return `${backendBaseUrl()}/${path}${search}`
}

function buildRequestHeaders(request: Request): Headers {
  const headers = new Headers()
  for (const [key, value] of request.headers.entries()) {
    if (!HOP_BY_HOP_HEADERS.has(key.toLowerCase())) {
      headers.set(key, value)
    }
  }

  const token = backendAuthToken()
  if (token && !headers.has('authorization') && !headers.has('x-api-key')) {
    headers.set('authorization', `Bearer ${token}`)
  }
  return headers
}

function buildResponseHeaders(response: Response): Headers {
  const headers = new Headers()
  for (const [key, value] of response.headers.entries()) {
    if (!HOP_BY_HOP_HEADERS.has(key.toLowerCase())) {
      headers.set(key, value)
    }
  }
  return headers
}

async function proxyRequest(request: NextRequest | Request, context: RouteContext): Promise<Response> {
  const params = await context.params
  const sourceUrl = new URL(request.url)
  const targetUrl = buildBackendUrl(params.path ?? [], sourceUrl.search)
  const hasBody = request.method !== 'GET' && request.method !== 'HEAD'
  const init: RequestInit & { duplex?: 'half' } = {
    method: request.method,
    headers: buildRequestHeaders(request),
    redirect: 'manual',
  }

  if (hasBody) {
    init.body = request.body
    init.duplex = 'half'
  }

  const response = await fetch(targetUrl, init)
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers: buildResponseHeaders(response),
  })
}

export const GET = proxyRequest
export const POST = proxyRequest
export const DELETE = proxyRequest
export const OPTIONS = proxyRequest
