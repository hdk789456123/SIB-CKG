import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import type { ConversationRecord } from '@/features/conversations/types'
import type { AgentResponse } from '@/lib/types'

const {
  useConversationStateMock,
  useChatStreamMock,
  getStableUserIdMock,
  memoryDialogMock,
} = vi.hoisted(() => ({
  useConversationStateMock: vi.fn(),
  useChatStreamMock: vi.fn(),
  getStableUserIdMock: vi.fn(),
  memoryDialogMock: vi.fn(),
}))

vi.mock('@/features/conversations/hooks/use-conversation-state', () => ({
  useConversationState: useConversationStateMock,
}))

vi.mock('@/features/chat/hooks/use-chat-stream', () => ({
  useChatStream: useChatStreamMock,
}))

vi.mock('@/features/conversations/storage', () => ({
  saveConversation: vi.fn(),
}))

vi.mock('@/features/user/storage', () => ({
  getStableUserId: getStableUserIdMock,
}))

vi.mock('@/components/MemoryDialog', () => ({
  MemoryDialog: (props: {
    memoryEnabled: boolean
    onClose: () => void
    open: boolean
    userId: string
  }) => {
    memoryDialogMock(props)
    return <div data-testid="memory-dialog-user-id">{props.userId}</div>
  },
}))

import HomePage from '@/app/page'
import { AppProviders } from '@/lib/providers'

function buildConversation(partial: Partial<ConversationRecord> & Pick<ConversationRecord, 'id'>): ConversationRecord {
  const now = Date.now()

  return {
    id: partial.id,
    title: partial.title ?? '未命名对话',
    messages: partial.messages ?? [],
    createdAt: partial.createdAt ?? now,
    updatedAt: partial.updatedAt ?? now,
  }
}

function buildAssistantResponse(): AgentResponse {
  return {
    task_type: 'fact_qa',
    plan: {
      sub_tasks: ['检索论文'],
      retrieval_focus: ['text'],
      expected_output_format: 'markdown',
      entities: ['Na'],
    },
    result: { answer: '上一轮回答' },
    citations: [{ source_name: '上一轮文献', modality: 'text', section: 'sec-1' }],
    traces: [{ name: '检索', detail: '已完成', status: 'completed' }],
    trust_report: {
      answer_supported: true,
      evidence_overlap: 0.9,
      unique_sources: 1,
      recommendation: '可信',
    },
  }
}

describe('HomePage workspace integration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getStableUserIdMock.mockReturnValue('user-1')
    Object.defineProperty(window.HTMLElement.prototype, 'scrollIntoView', {
      configurable: true,
      value: vi.fn(),
      writable: true,
    })

    const activeRecord = buildConversation({
      id: 'conv-1',
      title: '钠离子材料问答',
      messages: [],
    })

    useConversationStateMock.mockReturnValue({
      records: [activeRecord],
      activeId: 'conv-1',
      activeRecord,
      select: vi.fn(),
      create: vi.fn(() => activeRecord),
      refresh: vi.fn(),
    })

    useChatStreamMock.mockReturnValue({
      error: null,
      finalResponse: null,
      isStreaming: false,
      reset: vi.fn(),
      start: vi.fn(),
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '',
    })
  })

  it('renders the chat workspace shell with composer and sidebar tool entry', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(screen.getByRole('heading', { name: 'SIB-CKG' })).toBeInTheDocument()
    expect(screen.getByPlaceholderText('请输入你的研究问题…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '知识图谱' })).toBeInTheDocument()
  })

  it('renders polished workspace composer and keeps research controls visible', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(screen.getByText('开始一次新的正极材料研究对话')).toBeInTheDocument()
    expect(screen.getByText(/高压稳定性|掺杂改性|电化学曲线/)).toBeInTheDocument()
    expect(screen.getByPlaceholderText('请输入你的研究问题…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Hybrid · 混合召回' })).toBeInTheDocument()
    expect(screen.getByText(/Enter 发送 · Shift \+ Enter 换行/)).toBeInTheDocument()
  })

  it('shows a draggable workspace separator for resizing the composer panel', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(screen.getByRole('separator', { name: '拖拽调整工作区高度' })).toBeInTheDocument()
  })

  it('allows dragging the workspace separator to resize the composer panel', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    const separator = screen.getByRole('separator', { name: '拖拽调整工作区高度' })
    const composerPanel = screen.getByTestId('workspace-composer-panel')

    fireEvent.mouseDown(separator, { clientY: 100 })
    fireEvent.mouseMove(window, { clientY: 180 })
    fireEvent.mouseUp(window)

    expect(composerPanel).toHaveStyle({ height: '440px' })
  })

  it('shows context panel shell and toggle affordance', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(screen.getByRole('button', { name: '收起上下文' })).toBeInTheDocument()
    expect(screen.getByText('回答上下文')).toBeInTheDocument()
    expect(screen.getByText('证据、轨迹与可信度概览')).toBeInTheDocument()
    expect(screen.getByText(/暂无回答上下文/)).toBeInTheDocument()
  })

  it('opens tool dialog from sidebar without leaving workspace', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    fireEvent.click(screen.getByRole('button', { name: '知识图谱' }))

    expect(screen.getByRole('heading', { name: '知识图谱' })).toBeInTheDocument()
    expect(screen.getByText('图谱概览')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('请输入你的研究问题…')).toBeInTheDocument()
  })

  it('opens tool dialog with solid panel container', () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    fireEvent.click(screen.getByRole('button', { name: '知识图谱' }))

    const heading = screen.getByRole('heading', { name: '知识图谱' })
    const panel = heading.closest('[data-dialog-panel]')

    expect(panel).toBeInTheDocument()
    expect(panel).toHaveAttribute('data-surface', 'solid')
  })

  it('shows context loading instead of stale previous context while a new stream is running', () => {
    const activeRecord = buildConversation({
      id: 'conv-1',
      title: '钠离子材料问答',
      messages: [
        {
          id: 'assistant-old',
          role: 'assistant',
          content: '上一轮回答',
          response: buildAssistantResponse(),
          timestamp: Date.now() - 1000,
        },
      ],
    })

    useConversationStateMock.mockReturnValue({
      records: [activeRecord],
      activeId: 'conv-1',
      activeRecord,
      select: vi.fn(),
      create: vi.fn(() => activeRecord),
      refresh: vi.fn(),
    })

    const start = vi.fn()
    let isStreaming = false
    useChatStreamMock.mockReturnValue({
      error: null,
      finalResponse: null,
      isStreaming,
      reset: vi.fn(),
      start,
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '新的流式回答',
    })

    const view = render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    fireEvent.change(screen.getByPlaceholderText('请输入你的研究问题…'), { target: { value: '新的问题' } })
    fireEvent.click(screen.getByRole('button', { name: '发送' }))

    isStreaming = true
    useChatStreamMock.mockReturnValue({
      error: null,
      finalResponse: null,
      isStreaming,
      reset: vi.fn(),
      start,
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '新的流式回答',
    })
    view.rerender(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(screen.getByText('正在更新上下文')).toBeInTheDocument()
    expect(screen.queryByText('上一轮文献')).not.toBeInTheDocument()
  })

  it('does not render a retry button for context stream error state', () => {
    const activeRecord = buildConversation({
      id: 'conv-1',
      title: '钠离子材料问答',
      messages: [],
    })
    const start = vi.fn()

    useConversationStateMock.mockReturnValue({
      records: [activeRecord],
      activeId: 'conv-1',
      activeRecord,
      select: vi.fn(),
      create: vi.fn(() => activeRecord),
      refresh: vi.fn(),
    })

    useChatStreamMock.mockReturnValue({
      error: '请求超时',
      finalResponse: null,
      isStreaming: false,
      reset: vi.fn(),
      start,
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '',
    })

    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    fireEvent.change(screen.getByPlaceholderText('请输入你的研究问题…'), { target: { value: '触发错误' } })
    fireEvent.click(screen.getByRole('button', { name: '发送' }))

    expect(screen.getByText('回答流中断')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '重试' })).not.toBeInTheDocument()
  })

  it('preserves the draft when submit is rejected because stable user id is unavailable', () => {
    getStableUserIdMock.mockReturnValue('')

    const activeRecord = buildConversation({
      id: 'conv-1',
      title: '钠离子材料问答',
      messages: [],
    })
    const start = vi.fn()

    useConversationStateMock.mockReturnValue({
      records: [activeRecord],
      activeId: 'conv-1',
      activeRecord,
      select: vi.fn(),
      create: vi.fn(() => activeRecord),
      refresh: vi.fn(),
    })

    useChatStreamMock.mockReturnValue({
      error: null,
      finalResponse: null,
      isStreaming: false,
      reset: vi.fn(),
      start,
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '',
    })

    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    const composer = screen.getByPlaceholderText('请输入你的研究问题…')

    fireEvent.change(composer, {
      target: { value: '首条消息' },
    })
    fireEvent.click(screen.getByRole('button', { name: '发送' }))

    expect(start).not.toHaveBeenCalled()
    expect(composer).toHaveValue('首条消息')
  })

  it('submits chat requests with both session_id and stable user_id', () => {
    const activeRecord = buildConversation({
      id: 'conv-1',
      title: '钠离子材料问答',
      messages: [],
    })
    const start = vi.fn()

    useConversationStateMock.mockReturnValue({
      records: [activeRecord],
      activeId: 'conv-1',
      activeRecord,
      select: vi.fn(),
      create: vi.fn(() => activeRecord),
      refresh: vi.fn(),
    })

    useChatStreamMock.mockReturnValue({
      error: null,
      finalResponse: null,
      isStreaming: false,
      reset: vi.fn(),
      start,
      stop: vi.fn(),
      streamingPlan: null,
      streamingText: '',
    })

    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    fireEvent.change(screen.getByPlaceholderText('请输入你的研究问题…'), {
      target: { value: '新的问题' },
    })
    fireEvent.click(screen.getByRole('button', { name: '发送' }))

    expect(start).toHaveBeenCalledWith({
      query: '新的问题',
      mode: 'hybrid',
      history: [],
      session_id: 'conv-1',
      user_id: 'user-1',
    })
  })

  it('initializes stable user id after mount instead of during render', async () => {
    render(
      <AppProviders>
        <HomePage />
      </AppProviders>,
    )

    expect(memoryDialogMock).toHaveBeenCalled()
    expect(memoryDialogMock.mock.calls[0]?.[0]).toMatchObject({ userId: '' })

    await waitFor(() => {
      expect(memoryDialogMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ userId: 'user-1' }),
      )
    })
  })
})
