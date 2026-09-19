import { requestJson } from '@/lib/api/client'
import type {
  EvalReport,
  EvalRunPayload,
  EvalRunStartResponse,
  EvalRunStatusResponse,
} from '@/lib/types'

export function runRagasEval(payload: EvalRunPayload): Promise<EvalRunStartResponse> {
  return requestJson('/eval/ragas', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function fetchRagasEvalStatus(): Promise<EvalRunStatusResponse> {
  return requestJson('/eval/ragas/status', { cache: 'no-store' })
}

export function fetchRagasEvalReport(): Promise<EvalReport> {
  return requestJson('/eval/ragas/report', { cache: 'no-store' })
}
