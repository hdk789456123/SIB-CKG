import { useQuery } from '@tanstack/react-query'
import { useRef } from 'react'

import { fetchGraphData } from '@/lib/api/graph'

interface UseGraphQueryOptions {
  enabled?: boolean
}

const graphQueryKey = ['tools', 'graph'] as const

export function useGraphQuery({ enabled = true }: UseGraphQueryOptions = {}) {
  const shouldRefreshRef = useRef(false)

  const graphQuery = useQuery({
    queryKey: graphQueryKey,
    queryFn: async () => {
      const shouldRefresh = shouldRefreshRef.current
      shouldRefreshRef.current = false

      return shouldRefresh ? fetchGraphData({ refresh: true }) : fetchGraphData()
    },
    enabled,
  })

  const refresh = async () => {
    if (!enabled) return

    shouldRefreshRef.current = true
    await graphQuery.refetch({ throwOnError: true })
  }

  return {
    graphData: graphQuery.data ?? null,
    isLoading: graphQuery.isLoading,
    isFetching: graphQuery.isFetching,
    errorMessage: graphQuery.error instanceof Error ? graphQuery.error.message : null,
    refresh,
  }
}
