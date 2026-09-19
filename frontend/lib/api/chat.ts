import type { AgentResponse, QueryPayload } from '@/lib/types'
import { API_BASE } from '@/lib/api/client'

export interface StreamCallbacks {
  onPlan?: (plan: Record<string, unknown>) => void
  onToken?: (text: string) => void
  onDone?: (result: AgentResponse) => void
  onError?: (message: string) => void
}

export function runResearchTaskStream(
  payload: QueryPayload,
  callbacks: StreamCallbacks,
): () => void {
  const controller = new AbortController()

  fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: controller.signal,
  })
    .then(async (response) => {
      if (!response.ok || !response.body) {
        callbacks.onError?.(`HTTP ${response.status}`)
        return
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      const processFrame = (frame: string) => {
        if (!frame.trim()) return

        const event = frame.match(/^event:\s*(\S+)/m)?.[1] ?? 'message'
        const data = frame.match(/^data:\s*(.+)$/m)?.[1]
        if (!data) return

        try {
          const parsed = JSON.parse(data) as Record<string, unknown>

          if (event === 'plan') {
            callbacks.onPlan?.(parsed)
          } else if (event === 'token') {
            callbacks.onToken?.(String(parsed.text ?? ''))
          } else if (event === 'done') {
            callbacks.onDone?.(parsed as unknown as AgentResponse)
          } else if (event === 'error') {
            callbacks.onError?.(String(parsed.message ?? 'Unknown error'))
          }
        } catch {
          // skip malformed stream frame
        }
      }

      const processBufferedFrames = (treatRemainderAsFrame = false) => {
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''

        for (const frame of frames) {
          processFrame(frame)
        }

        if (treatRemainderAsFrame && buffer.trim()) {
          processFrame(buffer)
          buffer = ''
        }
      }

      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          buffer += decoder.decode()
          processBufferedFrames(true)
          break
        }

        buffer += decoder.decode(value, { stream: true })
        processBufferedFrames()
      }
    })
    .catch((error: Error) => {
      if (error.name !== 'AbortError') {
        callbacks.onError?.(error.message)
      }
    })

  return () => controller.abort()
}
