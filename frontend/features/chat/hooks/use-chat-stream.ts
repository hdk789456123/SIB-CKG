'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

import { runResearchTaskStream } from '@/lib/api/chat'
import type { AgentResponse, QueryPayload } from '@/lib/types'

export type StreamingPlan = AgentResponse['plan'] & { task_type?: string }

interface UseChatStreamResult {
  isStreaming: boolean
  streamingText: string
  streamingPlan: StreamingPlan | null
  finalResponse: AgentResponse | null
  error: string | null
  start: (payload: QueryPayload) => Promise<void>
  stop: () => void
  reset: () => void
}

function clearAbort(cancelRef: { current: (() => void) | null }) {
  cancelRef.current = null
}

export function useChatStream(): UseChatStreamResult {
  const cancelRef = useRef<(() => void) | null>(null)
  const activeRequestIdRef = useRef<number | null>(null)
  const requestSequenceRef = useRef(0)
  const isMountedRef = useRef(true)

  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [streamingPlan, setStreamingPlan] = useState<StreamingPlan | null>(null)
  const [finalResponse, setFinalResponse] = useState<AgentResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reset = useCallback(() => {
    if (!isMountedRef.current) return

    setStreamingText('')
    setStreamingPlan(null)
    setFinalResponse(null)
    setError(null)
  }, [])

  const stop = useCallback(() => {
    cancelRef.current?.()
    clearAbort(cancelRef)
    activeRequestIdRef.current = null

    if (isMountedRef.current) {
      setIsStreaming(false)
    }
  }, [])

  useEffect(() => {
    return () => {
      isMountedRef.current = false
      cancelRef.current?.()
      clearAbort(cancelRef)
      activeRequestIdRef.current = null
    }
  }, [])

  const start = useCallback(async (payload: QueryPayload) => {
    stop()
    reset()

    const requestId = requestSequenceRef.current + 1
    requestSequenceRef.current = requestId
    activeRequestIdRef.current = requestId

    if (isMountedRef.current) {
      setIsStreaming(true)
    }

    const isActiveRequest = () => isMountedRef.current && activeRequestIdRef.current === requestId

    cancelRef.current = runResearchTaskStream(payload, {
      onPlan: (plan) => {
        if (!isActiveRequest()) return
        setStreamingPlan(plan as StreamingPlan)
      },
      onToken: (token) => {
        if (!isActiveRequest()) return
        setStreamingText((prev) => prev + token)
      },
      onDone: (response) => {
        if (!isActiveRequest()) return
        setFinalResponse(response)
        activeRequestIdRef.current = null
        clearAbort(cancelRef)
        setIsStreaming(false)
      },
      onError: (message) => {
        if (!isActiveRequest()) return
        setError(message)
        activeRequestIdRef.current = null
        clearAbort(cancelRef)
        setIsStreaming(false)
      },
    })
  }, [reset, stop])

  return {
    isStreaming,
    streamingText,
    streamingPlan,
    finalResponse,
    error,
    start,
    stop,
    reset,
  }
}
