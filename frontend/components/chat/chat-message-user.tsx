import type { ChatMessageRecord } from '@/features/conversations/types'

interface ChatMessageUserProps {
  message: ChatMessageRecord
}

export function ChatMessageUser({ message }: ChatMessageUserProps) {
  return (
    <article className="flex justify-end">
      <div className="max-w-3xl rounded-[24px] rounded-br-md bg-[linear-gradient(135deg,#1d4ed8_0%,#2563eb_42%,#3b82f6_100%)] px-5 py-4 text-sm text-white shadow-[0_16px_36px_rgba(37,99,235,0.22)]">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="rounded-full bg-white/18 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-white/90">我的提问</div>
          <div className="text-[11px] text-white/80">
            {new Date(message.timestamp).toLocaleTimeString('zh-CN', {
              hour: '2-digit',
              minute: '2-digit',
            })}
          </div>
        </div>

        <p className="whitespace-pre-wrap leading-7">{message.content}</p>

        <div className="mt-3 flex justify-end">
          <div className="rounded-full bg-white/12 px-2.5 py-1 text-[11px] text-white/85">
            {message.mode ? `检索模式：${message.mode}` : '研究提问'}
          </div>
        </div>
      </div>
    </article>
  )
}
