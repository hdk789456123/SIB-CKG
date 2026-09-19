'use client'

import { useEffect, useRef } from 'react'

import { ChatMessageAssistant } from '@/components/chat/chat-message-assistant'
import { ChatMessageUser } from '@/components/chat/chat-message-user'
import type { StreamingPlan } from '@/features/chat/hooks/use-chat-stream'
import type { ConversationRecord } from '@/features/conversations/types'

interface ChatThreadProps {
  conversation: ConversationRecord | null
  loading: boolean
  streamingPlan: StreamingPlan | null
  streamingText: string
}

export function ChatThread({ conversation, loading, streamingPlan, streamingText }: ChatThreadProps) {
  const bottomAnchorRef = useRef<HTMLDivElement>(null)
  const hasMessages = Boolean(conversation && conversation.messages.length > 0)

  useEffect(() => {
    bottomAnchorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [conversation?.messages.length, loading, streamingText])

  if (!conversation || !hasMessages) {
    return null
  }

  return (
    <section className="mx-auto flex w-full max-w-[1080px] flex-1 flex-col gap-5 px-6 py-6">
      <div className="flex items-center justify-between rounded-2xl border border-[var(--workspace-border)] bg-white/88 px-4 py-3 shadow-[0_10px_24px_rgba(15,23,42,0.05)]">
        <div>
          <div className="text-sm font-semibold text-[var(--text-primary)]">当前对话</div>
          <div className="mt-1 text-xs text-[var(--text-muted)]">围绕同一研究主题持续追问，右侧会同步展示回答上下文</div>
        </div>
        <div className="rounded-full bg-[var(--workspace-panel-muted)] px-3 py-1 text-xs font-medium text-[var(--text-muted)]">
          {conversation.messages.length} 条消息
        </div>
      </div>

      {conversation.messages.map((message) =>
        message.role === 'user' ? (
          <ChatMessageUser key={message.id} message={message} />
        ) : (
          <ChatMessageAssistant key={message.id} message={message} />
        ),
      )}

      {loading || streamingText ? (
        <ChatMessageAssistant
          key="streaming-assistant"
          loading={loading}
          streamingPlan={streamingPlan}
          streamingText={streamingText}
        />
      ) : null}

      <div ref={bottomAnchorRef} />
    </section>
  )
}
