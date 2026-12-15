'use client'

import { useQuery } from '@tanstack/react-query'

import { fetchMemorySessionStatus } from '@/lib/api/memory'

const memoryStatusQueryKey = ['tools', 'memory', 'session-status'] as const

interface UseMemoryStatusQueryOptions {
  enabled?: boolean
}

export function useMemoryStatusQuery({ enabled = true }: UseMemoryStatusQueryOptions = {}) {
  return useQuery({
    queryKey: memoryStatusQueryKey,
    queryFn: fetchMemorySessionStatus,
    enabled,
    refetchOnMount: 'always',
  })
}
