import { requestJson } from '@/lib/api/client'
import type { GraphData } from '@/lib/types'

interface FetchGraphDataOptions {
  refresh?: boolean
}

export function fetchGraphData({ refresh = false }: FetchGraphDataOptions = {}): Promise<GraphData> {
  const path = refresh ? '/graph/data?refresh=true' : '/graph/data'
  return requestJson<GraphData>(path, { cache: 'no-store' })
}
