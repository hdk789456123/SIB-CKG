import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { StreamCallbacks } from '@/lib/api/chat'
import { useChatStream } from '@/features/chat/hooks/use-chat-stream'

const { runResearchTaskStreamMock } = vi.hoisted(() => ({
  runResearchTaskStreamMock: vi.fn(),
}))

vi.mock('@/lib/api/chat', () => ({
  runResearchTaskStream: runResearchTaskStreamMock,
}))

describe('useChatStream', () => {
  it('hydrates streaming plan, accumulates async tokens, and captures final response', async () => {
    let callbacks: StreamCallbacks | null = null

    runResearchTaskStreamMock.mockImplementation((_payload, inputCallbacks: StreamCallbacks) => {
      callbacks = inputCallbacks
      return vi.fn()
    })

    const { result } = renderHook(() => useChatStream())

    await act(async () => {
      await result.current.start({
        query: '测试问题',
        mode: 'hybrid',
        history: [],
      })
    })

    expect(result.current.isStreaming).toBe(true)

    await act(async () => {
      callbacks?.onPlan?.({
        task_type: 'fact_qa',
        sub_tasks: ['检索'],
        retrieval_focus: ['text'],
        expected_output_format: 'markdown',
        entities: ['Na'],
      })
      await Promise.resolve()
      callbacks?.onToken?.('第一段')
      await Promise.resolve()
      callbacks?.onToken?.('第二段')
      await Promise.resolve()
      callbacks?.onDone?.({
        task_type: 'fact_qa',
        plan: {
          sub_tasks: ['检索'],
          retrieval_focus: ['text'],
          expected_output_format: 'markdown',
          entities: ['Na'],
        },
        result: { answer: '最终答案' },
        citations: [],
        trust_report: null,
        traces: [],
      })
      await Promise.resolve()
    })

    expect(result.current.streamingPlan?.task_type).toBe('fact_qa')
    expect(result.current.streamingText).toBe('第一段第二段')
    expect(result.current.finalResponse?.result).toEqual({ answer: '最终答案' })
    expect(result.current.isStreaming).toBe(false)
    expect(result.current.error).toBeNull()
  })

  it('ignores stale callbacks after a stream is restarted', async () => {
    const callbackQueue: StreamCallbacks[] = []

    runResearchTaskStreamMock.mockImplementation((_payload, inputCallbacks: StreamCallbacks) => {
      callbackQueue.push(inputCallbacks)
      return vi.fn()
    })

    const { result } = renderHook(() => useChatStream())

    await act(async () => {
      await result.current.start({ query: 'first', mode: 'hybrid', history: [] })
      await result.current.start({ query: 'second', mode: 'dense', history: [] })
    })

    const [firstCallbacks, secondCallbacks] = callbackQueue

    await act(async () => {
      firstCallbacks.onToken?.('旧token')
      firstCallbacks.onPlan?.({ task_type: 'fact_qa', sub_tasks: [], retrieval_focus: [], expected_output_format: 'x', entities: [] })
      firstCallbacks.onError?.('旧错误')
      await Promise.resolve()
    })

    expect(result.current.streamingText).toBe('')
    expect(result.current.streamingPlan).toBeNull()
    expect(result.current.error).toBeNull()
    expect(result.current.isStreaming).toBe(true)

    await act(async () => {
      secondCallbacks.onToken?.('新token')
      secondCallbacks.onDone?.({
        task_type: 'fact_qa',
        plan: {
          sub_tasks: [],
          retrieval_focus: [],
          expected_output_format: 'x',
          entities: [],
        },
        result: { answer: '新答案' },
        citations: [],
        trust_report: null,
        traces: [],
      })
      await Promise.resolve()
    })

    expect(result.current.streamingText).toBe('新token')
    expect(result.current.finalResponse?.result).toEqual({ answer: '新答案' })
    expect(result.current.error).toBeNull()
    expect(result.current.isStreaming).toBe(false)
  })

  it('cancels in-flight stream on unmount', async () => {
    const cancel = vi.fn()

    runResearchTaskStreamMock.mockImplementation((_payload, _inputCallbacks: StreamCallbacks) => cancel)

    const { result, unmount } = renderHook(() => useChatStream())

    await act(async () => {
      await result.current.start({ query: 'test', mode: 'hybrid', history: [] })
    })

    unmount()

    expect(cancel).toHaveBeenCalledTimes(1)
  })
})
