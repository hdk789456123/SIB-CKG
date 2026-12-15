import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import { useMemoryQueries } from '@/features/tools/memory/hooks/use-memory-queries'

const {
  fetchMemoriesMock,
  saveMemoryMock,
  deleteMemoryMock,
  clearMemoriesMock,
} = vi.hoisted(() => ({
  fetchMemoriesMock: vi.fn(),
  saveMemoryMock: vi.fn(),
  deleteMemoryMock: vi.fn(),
  clearMemoriesMock: vi.fn(),
}))

vi.mock('@/lib/api/memory', () => ({
  fetchMemories: fetchMemoriesMock,
  saveMemory: saveMemoryMock,
  deleteMemory: deleteMemoryMock,
  clearMemories: clearMemoriesMock,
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

describe('useMemoryQueries', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('loads memory list when enabled and user id is provided', async () => {
    fetchMemoriesMock.mockResolvedValue({
      user_id: 'u-1',
      total: 1,
      memories: [
        {
          id: 1,
          memory_type: 'fact',
          content: 'Na-ion fact',
          source_query: '',
          importance: 1,
          created_at: null,
        },
      ],
    })

    const { result } = renderHook(
      () => useMemoryQueries({ userId: 'u-1', memoryEnabled: true, limit: 50 }),
      { wrapper: createWrapper() },
    )

    await waitFor(() => {
      expect(result.current.memories).toHaveLength(1)
    })

    expect(fetchMemoriesMock).toHaveBeenCalledWith('u-1', 50)
  })

  it('does not fetch when memory is disabled', async () => {
    renderHook(() => useMemoryQueries({ userId: 'u-1', memoryEnabled: false, limit: 50 }), {
      wrapper: createWrapper(),
    })

    await act(async () => {
      await Promise.resolve()
    })

    expect(fetchMemoriesMock).not.toHaveBeenCalled()
  })

  it('saves memory then refreshes list', async () => {
    fetchMemoriesMock
      .mockResolvedValueOnce({ user_id: 'u-1', total: 0, memories: [] })
      .mockResolvedValueOnce({
        user_id: 'u-1',
        total: 1,
        memories: [
          {
            id: 2,
            memory_type: 'fact',
            content: 'new memory',
            source_query: '',
            importance: 1,
            created_at: null,
          },
        ],
      })

    saveMemoryMock.mockResolvedValue({ ok: true, message: 'ok' })

    const { result } = renderHook(
      () => useMemoryQueries({ userId: 'u-1', memoryEnabled: true, limit: 50 }),
      { wrapper: createWrapper() },
    )

    await waitFor(() => expect(result.current.memories).toHaveLength(0))

    await act(async () => {
      await result.current.saveMemory({ content: 'new memory', memory_type: 'fact', importance: 1 })
    })

    expect(saveMemoryMock).toHaveBeenCalledWith({
      user_id: 'u-1',
      content: 'new memory',
      memory_type: 'fact',
      importance: 1,
    })

    await waitFor(() => {
      expect(result.current.memories).toHaveLength(1)
    })
  })

  it('deletes one memory then refreshes list', async () => {
    fetchMemoriesMock
      .mockResolvedValueOnce({
        user_id: 'u-1',
        total: 1,
        memories: [
          {
            id: 5,
            memory_type: 'fact',
            content: 'to delete',
            source_query: '',
            importance: 1,
            created_at: null,
          },
        ],
      })
      .mockResolvedValueOnce({ user_id: 'u-1', total: 0, memories: [] })

    deleteMemoryMock.mockResolvedValue({ ok: true, deleted_id: 5 })

    const { result } = renderHook(
      () => useMemoryQueries({ userId: 'u-1', memoryEnabled: true, limit: 50 }),
      { wrapper: createWrapper() },
    )

    await waitFor(() => expect(result.current.memories).toHaveLength(1))

    await act(async () => {
      await result.current.deleteMemory(5)
    })

    expect(deleteMemoryMock).toHaveBeenCalledWith(5, 'u-1')

    await waitFor(() => {
      expect(result.current.memories).toHaveLength(0)
    })
  })

  it('clears all memories then refreshes list', async () => {
    fetchMemoriesMock
      .mockResolvedValueOnce({
        user_id: 'u-1',
        total: 2,
        memories: [
          {
            id: 1,
            memory_type: 'fact',
            content: 'a',
            source_query: '',
            importance: 1,
            created_at: null,
          },
          {
            id: 2,
            memory_type: 'summary',
            content: 'b',
            source_query: '',
            importance: 1,
            created_at: null,
          },
        ],
      })
      .mockResolvedValueOnce({ user_id: 'u-1', total: 0, memories: [] })

    clearMemoriesMock.mockResolvedValue({ ok: true, deleted_count: 2 })

    const { result } = renderHook(
      () => useMemoryQueries({ userId: 'u-1', memoryEnabled: true, limit: 50 }),
      { wrapper: createWrapper() },
    )

    await waitFor(() => expect(result.current.memories).toHaveLength(2))

    await act(async () => {
      await result.current.clearMemories()
    })

    expect(clearMemoriesMock).toHaveBeenCalledWith('u-1')

    await waitFor(() => {
      expect(result.current.memories).toHaveLength(0)
    })
  })
})
