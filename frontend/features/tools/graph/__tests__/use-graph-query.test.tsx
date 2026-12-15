import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useGraphQuery } from '@/features/tools/graph/hooks/use-graph-query'
import type { GraphData } from '@/lib/types'

const { fetchGraphDataMock } = vi.hoisted(() => ({
  fetchGraphDataMock: vi.fn<() => Promise<GraphData>>(),
}))

vi.mock('@/lib/api/graph', () => ({
  fetchGraphData: fetchGraphDataMock,
}))

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

function createDeferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })

  return { promise, resolve, reject }
}

describe('useGraphQuery', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('keeps the initial query normal, then refreshes with refresh=true and updates graph data', async () => {
    fetchGraphDataMock
      .mockResolvedValueOnce({
        nodes: [{ id: 'n-1', label: 'Initial node', type: 'concept', color: '#111111', degree: 1 }],
        links: [],
      })
      .mockResolvedValueOnce({
        nodes: [{ id: 'n-2', label: 'Refreshed node', type: 'concept', color: '#222222', degree: 2 }],
        links: [],
      })

    const { result } = renderHook(() => useGraphQuery(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => {
      expect(result.current.graphData?.nodes[0]?.label).toBe('Initial node')
    })

    expect(fetchGraphDataMock).toHaveBeenNthCalledWith(1)

    await act(async () => {
      await result.current.refresh()
    })

    expect(fetchGraphDataMock).toHaveBeenNthCalledWith(2, { refresh: true })

    await waitFor(() => {
      expect(result.current.graphData?.nodes[0]?.label).toBe('Refreshed node')
    })
  })

  it('shows isFetching while a manual refresh is in flight', async () => {
    const refreshDeferred = createDeferred<GraphData>()

    fetchGraphDataMock
      .mockResolvedValueOnce({
        nodes: [{ id: 'n-1', label: 'Initial node', type: 'concept', color: '#111111', degree: 1 }],
        links: [],
      })
      .mockImplementationOnce(() => refreshDeferred.promise)

    const { result } = renderHook(() => useGraphQuery(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => {
      expect(result.current.graphData?.nodes[0]?.label).toBe('Initial node')
    })

    let refreshPromise: Promise<unknown>
    act(() => {
      refreshPromise = result.current.refresh()
    })

    await waitFor(() => {
      expect(fetchGraphDataMock).toHaveBeenNthCalledWith(2, { refresh: true })
      expect(result.current.isFetching).toBe(true)
    })

    refreshDeferred.resolve({
      nodes: [{ id: 'n-2', label: 'Refreshed node', type: 'concept', color: '#222222', degree: 2 }],
      links: [],
    })

    await act(async () => {
      await refreshPromise
    })

    await waitFor(() => {
      expect(result.current.isFetching).toBe(false)
      expect(result.current.graphData?.nodes[0]?.label).toBe('Refreshed node')
    })
  })

  it('surfaces manual refresh errors through hook state', async () => {
    fetchGraphDataMock
      .mockResolvedValueOnce({
        nodes: [{ id: 'n-1', label: 'Initial node', type: 'concept', color: '#111111', degree: 1 }],
        links: [],
      })
      .mockRejectedValueOnce(new Error('Refresh failed'))

    const { result } = renderHook(() => useGraphQuery(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => {
      expect(result.current.graphData?.nodes[0]?.label).toBe('Initial node')
    })

    const refreshPromise = act(async () => {
      await result.current.refresh()
    })

    await expect(refreshPromise).rejects.toThrow('Refresh failed')

    await waitFor(() => {
      expect(result.current.errorMessage).toBe('Refresh failed')
    })
  })
})
