import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { MemoryDialog } from '@/components/MemoryDialog'

const { useMemoryStatusQueryMock, useMemoryQueriesMock } = vi.hoisted(() => ({
  useMemoryStatusQueryMock: vi.fn(),
  useMemoryQueriesMock: vi.fn(),
}))

vi.mock('@/features/tools/memory/hooks/use-memory-status-query', () => ({
  useMemoryStatusQuery: useMemoryStatusQueryMock,
}))

vi.mock('@/features/tools/memory/hooks/use-memory-queries', () => ({
  useMemoryQueries: useMemoryQueriesMock,
}))

const baseMemoryQueries = {
  memories: [],
  total: 0,
  isInitialLoading: false,
  isFetching: false,
  isSaving: false,
  isDeleting: false,
  isClearing: false,
  errorMessage: null,
  refresh: vi.fn(),
  saveMemory: vi.fn(),
  deleteMemory: vi.fn(),
  clearMemories: vi.fn(),
}

describe('MemoryDialog runtime status', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useMemoryQueriesMock.mockReturnValue(baseMemoryQueries)
  })

  it('shows the backend message when runtime memory is disabled', () => {
    useMemoryStatusQueryMock.mockReturnValue({
      data: {
        enabled: false,
        checkpointer: false,
        message: '持久化记忆后端不可用',
      },
      isLoading: false,
      isFetching: false,
      error: null,
    })

    render(<MemoryDialog open onClose={() => {}} userId="user-1" />)

    expect(screen.getByText('持久化记忆后端不可用')).toBeInTheDocument()
    expect(screen.queryByText('手动写入记忆')).not.toBeInTheDocument()
    expect(useMemoryQueriesMock).toHaveBeenCalledWith(
      expect.objectContaining({ userId: 'user-1', memoryEnabled: false }),
    )
  })

  it('shows the backend message when checkpointer is unavailable', () => {
    useMemoryStatusQueryMock.mockReturnValue({
      data: {
        enabled: true,
        checkpointer: false,
        message: 'Checkpointer 未配置，长期记忆尚未完全就绪',
      },
      isLoading: false,
      isFetching: false,
      error: null,
    })

    render(<MemoryDialog open onClose={() => {}} userId="user-1" />)

    expect(screen.getByText('Checkpointer 未配置，长期记忆尚未完全就绪')).toBeInTheDocument()
    expect(screen.queryByText('手动写入记忆')).not.toBeInTheDocument()
    expect(useMemoryQueriesMock).toHaveBeenCalledWith(
      expect.objectContaining({ userId: 'user-1', memoryEnabled: false }),
    )
  })

  it('renders the memory list when runtime memory is healthy', () => {
    useMemoryStatusQueryMock.mockReturnValue({
      data: {
        enabled: true,
        checkpointer: true,
        message: 'ok',
      },
      isLoading: false,
      isFetching: false,
      error: null,
    })
    useMemoryQueriesMock.mockReturnValue({
      ...baseMemoryQueries,
      memories: [
        {
          id: 1,
          memory_type: 'fact',
          content: '记住用户关注钠离子材料',
          source_query: '',
          importance: 1,
          created_at: null,
        },
      ],
    })

    render(<MemoryDialog open onClose={() => {}} userId="user-1" />)

    expect(screen.getByText('@user-1 · 1 条记忆')).toBeInTheDocument()
    expect(screen.getByText('记住用户关注钠离子材料')).toBeInTheDocument()
    expect(useMemoryQueriesMock).toHaveBeenCalledWith(
      expect.objectContaining({ userId: 'user-1', memoryEnabled: true }),
    )
  })

  it('keeps showing the checking state while cached healthy status is refetching', () => {
    useMemoryStatusQueryMock.mockReturnValue({
      data: {
        enabled: true,
        checkpointer: true,
        message: 'ok',
      },
      isLoading: false,
      isFetching: true,
      error: null,
    })

    render(<MemoryDialog open onClose={() => {}} userId="user-1" />)

    expect(screen.getAllByText('正在检查记忆服务状态…')).not.toHaveLength(0)
    expect(screen.queryByText('手动写入记忆')).not.toBeInTheDocument()
    expect(useMemoryQueriesMock).toHaveBeenCalledWith(
      expect.objectContaining({ userId: 'user-1', memoryEnabled: false }),
    )
  })

  it('uses runtime readiness booleans even when the backend message is empty', () => {
    useMemoryStatusQueryMock.mockReturnValue({
      data: {
        enabled: false,
        checkpointer: false,
        message: '',
      },
      isLoading: false,
      isFetching: false,
      error: null,
    })

    render(<MemoryDialog open onClose={() => {}} userId="user-1" />)

    expect(screen.getByText('记忆后端未就绪，请检查服务配置后重试。')).toBeInTheDocument()
    expect(screen.queryByText('手动写入记忆')).not.toBeInTheDocument()
    expect(useMemoryQueriesMock).toHaveBeenCalledWith(
      expect.objectContaining({ userId: 'user-1', memoryEnabled: false }),
    )
  })
})
