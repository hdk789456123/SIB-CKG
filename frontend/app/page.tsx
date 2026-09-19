'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import { CitationInline } from '@/components/CitationInline'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { EvalDialog } from '@/components/EvalDialog'
import { ImageSearchDialog } from '@/components/ImageSearchDialog'
import { KnowledgeGraphDialog } from '@/components/KnowledgeGraphDialog'
import { MemoryDialog } from '@/components/MemoryDialog'
import { ChatComposer } from '@/components/chat/chat-composer'
import { ChatThread } from '@/components/chat/chat-thread'
import { AppShell } from '@/components/layout/app-shell'
import { AppSidebar } from '@/components/layout/app-sidebar'
import { ContextToggle } from '@/components/layout/context-toggle'
import { type SidebarToolKey, SIDEBAR_TOOLS } from '@/components/layout/sidebar-tools'
import { TraceTimeline } from '@/components/TraceTimeline'
import { TrustCard } from '@/components/TrustCard'
import { Topbar } from '@/components/workspace/topbar'
import { WorkspaceErrorState } from '@/components/workspace/workspace-error-state'
import { WorkspaceLoadingState } from '@/components/workspace/workspace-loading-state'
import { WelcomeState } from '@/components/workspace/welcome-state'
import { useChatStream } from '@/features/chat/hooks/use-chat-stream'
import { mapAgentResponseToContextSections } from '@/features/research-result/mappers'
import { useConversationState } from '@/features/conversations/hooks/use-conversation-state'
import { saveConversation } from '@/features/conversations/storage'
import { getStableUserId } from '@/features/user/storage'
import type { ChatMessageRecord, ConversationRecord } from '@/features/conversations/types'
import type { AgentResponse, ConversationMessage } from '@/lib/types'

interface ScopedStreamError {
  conversationId: string
  message: string
}

function createUserMessage(content: string, mode: string): ChatMessageRecord {
  return {
    id: crypto.randomUUID(),
    role: 'user',
    content,
    mode,
    timestamp: Date.now(),
  }
}

function createAssistantMessage(response: AgentResponse): ChatMessageRecord {
  const content =
    'answer' in response.result
      ? response.result.answer
      : response.result.summary ?? JSON.stringify(response.result, null, 2)

  return {
    id: crypto.randomUUID(),
    role: 'assistant',
    content,
    response,
    timestamp: Date.now(),
  }
}

function mapHistory(messages: ChatMessageRecord[]): ConversationMessage[] {
  return messages.map((message) => ({ role: message.role, content: message.content }))
}

function persistConversation(record: ConversationRecord): void {
  saveConversation({ ...record, updatedAt: Date.now() })
}

export default function HomePage() {
  const { records, activeId, activeRecord, select, create, refresh } = useConversationState()
  const [activeToolKey, setActiveToolKey] = useState<SidebarToolKey | null>(null)
  const [contextOpen, setContextOpen] = useState(true)
  const [pendingConversationId, setPendingConversationId] = useState<string | null>(null)
  const [streamError, setStreamError] = useState<ScopedStreamError | null>(null)
  const [composerHeight, setComposerHeight] = useState(360)
  const dragStartYRef = useRef<number | null>(null)
  const dragStartHeightRef = useRef<number | null>(null)

  const {
    error,
    finalResponse,
    isStreaming,
    reset,
    start,
    stop,
    streamingPlan,
    streamingText,
  } = useChatStream()

  useEffect(() => {
    if (!finalResponse || !pendingConversationId) return

    const record = records.find((item) => item.id === pendingConversationId)
    if (!record) return

    persistConversation({
      ...record,
      messages: [...record.messages, createAssistantMessage(finalResponse)],
    })

    refresh()
    setPendingConversationId(null)
    reset()
  }, [finalResponse, pendingConversationId, records, refresh, reset])

  useEffect(() => {
    if (!error || !pendingConversationId) return

    setStreamError({
      conversationId: pendingConversationId,
      message: error,
    })

    setPendingConversationId(null)
    reset()
  }, [error, pendingConversationId, reset])

  const toolLabel = useMemo(
    () => SIDEBAR_TOOLS.find((tool) => tool.key === activeToolKey)?.label ?? '未选择工具',
    [activeToolKey],
  )

  const showWelcomeState = !activeRecord || activeRecord.messages.length === 0
  const showLiveStream = pendingConversationId !== null && pendingConversationId === activeId
  const activeError = streamError?.conversationId === activeId ? streamError.message : null
  const latestAssistantMessage = useMemo(
    () => [...(activeRecord?.messages ?? [])].reverse().find((message) => message.role === 'assistant' && message.response),
    [activeRecord],
  )
  const contextResponse = latestAssistantMessage?.response ?? null
  const contextSections = useMemo(
    () => (contextResponse ? mapAgentResponseToContextSections(contextResponse) : null),
    [contextResponse],
  )
  const contextIsLoading = showLiveStream && isStreaming
  const [stableUserId, setStableUserId] = useState('')
  const memoryUserId = stableUserId

  useEffect(() => {
    setStableUserId(getStableUserId())
  }, [])

  const clearTransientStreamState = () => {
    stop()
    reset()
    setPendingConversationId(null)
    setStreamError(null)
  }

  const handleConversationSelect = (conversationId: string) => {
    clearTransientStreamState()
    select(conversationId)
  }

  const handleNewConversation = () => {
    clearTransientStreamState()
    create()
  }

  const handleSubmit = (query: string, mode: string) => {
    if (!stableUserId) return false

    setStreamError(null)

    const baseRecord = activeRecord ?? create(query)
    const history = mapHistory(baseRecord.messages)
    const userMessage = createUserMessage(query, mode)

    persistConversation({
      ...baseRecord,
      messages: [...baseRecord.messages, userMessage],
      title: baseRecord.title === '新对话' ? query.slice(0, 40) || '新对话' : baseRecord.title,
    })

    refresh()
    select(baseRecord.id)
    setPendingConversationId(baseRecord.id)

    void start({
      query,
      mode,
      history,
      session_id: baseRecord.id,
      user_id: stableUserId,
    })

    return true
  }

  const startWorkspaceResize = (clientY: number) => {
    dragStartYRef.current = clientY
    dragStartHeightRef.current = composerHeight
    document.body.style.cursor = 'row-resize'
    document.body.style.userSelect = 'none'

    const handleMouseMove = (event: MouseEvent) => {
      if (dragStartYRef.current === null || dragStartHeightRef.current === null) return

      const delta = event.clientY - dragStartYRef.current
      const nextHeight = Math.min(Math.max(dragStartHeightRef.current + delta, 280), 560)
      setComposerHeight(nextHeight)
    }

    const handleMouseUp = () => {
      dragStartYRef.current = null
      dragStartHeightRef.current = null
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
      document.body.style.removeProperty('cursor')
      document.body.style.removeProperty('user-select')
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
  }

  useEffect(() => {
    return () => {
      document.body.style.removeProperty('cursor')
      document.body.style.removeProperty('user-select')
    }
  }, [])

  return (
    <AppShell
      sidebar={
        <AppSidebar
          activeConversationId={activeId}
          activeToolKey={activeToolKey}
          conversations={records}
          onConversationSelect={handleConversationSelect}
          onNewConversation={handleNewConversation}
          onToolSelect={(toolKey) => {
            setActiveToolKey(toolKey)
          }}
        />
      }
      topbar={
        <Topbar
          subtitle={`当前工具：${toolLabel}`}
          title={activeRecord?.title ?? 'SIB-CKG 工作台'}
          actions={<ContextToggle onToggle={() => setContextOpen((prev) => !prev)} open={contextOpen} />}
        />
      }
    >
      <section className="flex h-full min-h-full gap-4">
        <ErrorBoundary label="主聊天工作区" resetKeys={[activeId, pendingConversationId]}>
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="min-h-0 flex-1 overflow-y-auto">
              {showWelcomeState ? (
                <WelcomeState />
              ) : (
                <ChatThread
                  conversation={activeRecord}
                  loading={showLiveStream && isStreaming}
                  streamingPlan={showLiveStream ? streamingPlan : null}
                  streamingText={showLiveStream ? streamingText : ''}
                />
              )}

              {activeError ? (
                <div className="mx-auto mt-4 w-full max-w-4xl rounded-lg border border-[var(--danger-500)]/30 bg-[var(--surface-base)] px-4 py-3 text-sm text-[var(--danger-500)]">
                  流式请求失败：{activeError}
                </div>
              ) : null}
            </div>

            <div
              aria-label="拖拽调整工作区高度"
              aria-orientation="horizontal"
              className="group flex h-5 cursor-row-resize items-center px-4"
              role="separator"
              onMouseDown={(event) => {
                event.preventDefault()
                startWorkspaceResize(event.clientY)
              }}
            >
              <div className="relative h-3 w-full">
                <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[var(--workspace-border)] transition group-hover:bg-[var(--workspace-border-strong)]" />
                <div className="absolute left-1/2 top-1/2 h-1.5 w-24 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[var(--workspace-border)] transition group-hover:bg-[var(--brand-500)]" />
              </div>
            </div>

            <div data-testid="workspace-composer-panel" style={{ height: `${composerHeight}px` }}>
              <ChatComposer
                loading={isStreaming}
                onStop={() => {
                  clearTransientStreamState()
                }}
                onSubmit={handleSubmit}
              />
            </div>
          </div>
        </ErrorBoundary>

        {contextOpen ? (
          <aside className="hidden w-[376px] shrink-0 flex-col overflow-hidden rounded-[28px] border border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] shadow-[var(--workspace-shadow-md)] lg:flex">
            <div className="border-b border-[var(--workspace-border)] px-5 py-4">
              <div className="inline-flex items-center rounded-full bg-[var(--workspace-panel-muted)] px-2.5 py-1 text-[11px] font-semibold text-[var(--brand-600)]">
                分析侧栏
              </div>
              <h3 className="mt-3 text-base font-semibold text-[var(--text-primary)]">回答上下文</h3>
              <p className="mt-1 text-sm text-[var(--text-muted)]">证据、轨迹与可信度概览</p>
            </div>
            <ErrorBoundary label="上下文面板" resetKeys={[activeId, latestAssistantMessage?.id, Boolean(activeError)]}>
              <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
                {contextIsLoading ? (
                  <WorkspaceLoadingState />
                ) : activeError ? (
                  <WorkspaceErrorState
                    message={activeError}
                    title="回答流中断"
                  />
                ) : !contextResponse || !contextSections ? (
                  <div className="rounded-[24px] border border-dashed border-[var(--workspace-border)] bg-white px-4 py-5 text-sm text-[var(--text-muted)] shadow-[0_10px_24px_rgba(15,23,42,0.04)]">
                    <p className="font-medium text-[var(--text-primary)]">暂无回答上下文</p>
                    <p className="mt-2 leading-6">
                      先在主聊天区发起一次提问，回答完成后，计划、引用、执行轨迹与可信度会自动同步到这里。
                    </p>
                  </div>
                ) : (
                  <>
                    {contextSections.plan ? (
                      <section className="rounded-[24px] border border-[var(--workspace-border)] bg-white p-4 shadow-[0_12px_28px_rgba(15,23,42,0.05)]">
                        <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--text-muted)]">Plan Snapshot</div>
                        <p className="mt-3 text-sm font-semibold text-[var(--text-primary)]">
                          任务类型：{contextSections.plan.taskTypeLabel}
                        </p>
                        <p className="mt-1 text-xs leading-5 text-[var(--text-muted)]">
                          输出格式：{contextSections.plan.expectedOutputFormat || '未指定'}
                        </p>
                      </section>
                    ) : null}
                    <CitationInline citations={contextResponse.citations} defaultOpen />
                    {contextResponse.trust_report ? <TrustCard trust={contextResponse.trust_report} /> : null}
                    <TraceTimeline data={contextResponse} defaultOpen />
                  </>
                )}
              </div>
            </ErrorBoundary>
          </aside>
        ) : null}
      </section>

      <KnowledgeGraphDialog open={activeToolKey === 'graph'} onClose={() => setActiveToolKey(null)} />
      <ImageSearchDialog open={activeToolKey === 'image-search'} onClose={() => setActiveToolKey(null)} />
      <MemoryDialog
        onClose={() => setActiveToolKey(null)}
        open={activeToolKey === 'memory'}
        userId={memoryUserId}
      />
      <EvalDialog open={activeToolKey === 'evaluation'} onClose={() => setActiveToolKey(null)} />
    </AppShell>
  )
}
