import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { fetchRagasEvalReport, fetchRagasEvalStatus, runRagasEval } from '@/lib/api/eval'
import type { EvalRunPayload } from '@/lib/types'

interface UseEvalReportOptions {
  enabled?: boolean
}

const STATUS_KEY = ['tools', 'eval', 'status'] as const
const REPORT_KEY = ['tools', 'eval', 'report'] as const

export function useEvalReport({ enabled = true }: UseEvalReportOptions = {}) {
  const queryClient = useQueryClient()

  const runMutation = useMutation({
    mutationFn: (payload: EvalRunPayload) => runRagasEval(payload),
    onMutate: async () => {
      queryClient.setQueryData(STATUS_KEY, { status: 'running' as const })
      queryClient.removeQueries({ queryKey: REPORT_KEY })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STATUS_KEY })
    },
    onError: (error) => {
      queryClient.setQueryData(STATUS_KEY, {
        status: 'error' as const,
        error: error instanceof Error ? error.message : '评测启动失败',
      })
    },
  })

  const statusQuery = useQuery({
    queryKey: STATUS_KEY,
    queryFn: fetchRagasEvalStatus,
    enabled,
    refetchInterval: (query) => {
      if (query.state.error) return false
      const status = query.state.data?.status
      return status === 'running' ? 2000 : false
    },
  })

  const reportQuery = useQuery({
    queryKey: REPORT_KEY,
    queryFn: fetchRagasEvalReport,
    enabled: enabled && statusQuery.data?.status === 'done',
  })

  const hasQueryError =
    runMutation.error != null ||
    statusQuery.error != null ||
    reportQuery.error != null

  const status = runMutation.isPending
    ? 'running'
    : hasQueryError
      ? 'error'
      : (statusQuery.data?.status ?? 'idle')

  const errorMessageFromStatus = statusQuery.data?.status === 'error' ? statusQuery.data.error : undefined
  const fallbackError =
    (runMutation.error instanceof Error && runMutation.error.message) ||
    (statusQuery.error instanceof Error && statusQuery.error.message) ||
    (reportQuery.error instanceof Error && reportQuery.error.message) ||
    ''

  return {
    status,
    report: reportQuery.data ?? null,
    isRunning: status === 'running',
    isFetchingStatus: statusQuery.isFetching,
    isFetchingReport: reportQuery.isFetching,
    errorMessage: errorMessageFromStatus ?? fallbackError,
    runEval: runMutation.mutateAsync,
    refreshStatus: statusQuery.refetch,
  }
}
