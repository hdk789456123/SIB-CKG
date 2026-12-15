import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { clearMemories, deleteMemory, fetchMemories, saveMemory } from '@/lib/api/memory'
import type { SaveMemoryPayload } from '@/lib/types'

const memoryQueryKey = (userId: string, limit: number) => ['tools', 'memory', userId, limit] as const

type SaveInput = Omit<SaveMemoryPayload, 'user_id'>

interface UseMemoryQueriesOptions {
  userId: string
  memoryEnabled: boolean
  limit?: number
  enabled?: boolean
}

export function useMemoryQueries({
  userId,
  memoryEnabled,
  limit = 50,
  enabled = true,
}: UseMemoryQueriesOptions) {
  const queryClient = useQueryClient()
  const canQuery = enabled && memoryEnabled && Boolean(userId)
  const queryKey = memoryQueryKey(userId, limit)

  const listQuery = useQuery({
    queryKey,
    queryFn: () => fetchMemories(userId, limit),
    enabled: canQuery,
  })

  const refresh = async () => {
    if (!canQuery) return
    await listQuery.refetch()
  }

  const saveMutation = useMutation({
    mutationFn: async (payload: SaveInput) => {
      if (!userId) throw new Error('缺少用户 ID')
      return saveMemory({ ...payload, user_id: userId })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: async (memoryId: number) => {
      if (!userId) throw new Error('缺少用户 ID')
      return deleteMemory(memoryId, userId)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey })
    },
  })

  const clearMutation = useMutation({
    mutationFn: async () => {
      if (!userId) throw new Error('缺少用户 ID')
      return clearMemories(userId)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey })
    },
  })

  const error = listQuery.error ?? saveMutation.error ?? deleteMutation.error ?? clearMutation.error

  return {
    memories: listQuery.data?.memories ?? [],
    total: listQuery.data?.total ?? 0,
    isInitialLoading: listQuery.isLoading,
    isFetching: listQuery.isFetching,
    isSaving: saveMutation.isPending,
    isDeleting: deleteMutation.isPending,
    isClearing: clearMutation.isPending,
    errorMessage: error instanceof Error ? error.message : null,
    refresh,
    saveMemory: saveMutation.mutateAsync,
    deleteMemory: deleteMutation.mutateAsync,
    clearMemories: clearMutation.mutateAsync,
  }
}
