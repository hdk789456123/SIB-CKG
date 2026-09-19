import { Plus, MessageSquareText } from 'lucide-react'

import { SidebarTools, type SidebarToolKey } from '@/components/layout/sidebar-tools'
import { Button } from '@/components/ui/button'
import type { ConversationRecord } from '@/features/conversations/types'
import { cn } from '@/lib/utils'

interface AppSidebarProps {
  conversations: ConversationRecord[]
  activeConversationId: string | null
  activeToolKey?: SidebarToolKey | null
  onConversationSelect: (conversationId: string) => void
  onNewConversation: () => void
  onToolSelect: (toolKey: SidebarToolKey) => void
}

export function AppSidebar({
  conversations,
  activeConversationId,
  activeToolKey = null,
  onConversationSelect,
  onNewConversation,
  onToolSelect,
}: AppSidebarProps) {
  return (
    <aside className="flex h-full w-[304px] flex-col border-r border-[var(--workspace-border)] bg-[var(--workspace-panel)]/96 shadow-[6px_0_28px_rgba(15,23,42,0.04)] backdrop-blur-xl">
      <div className="space-y-4 border-b border-[var(--workspace-border)] px-5 pb-5 pt-6">
        <div className="space-y-2">
          <div className="inline-flex items-center rounded-full border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2.5 py-1 text-[11px] font-semibold tracking-[0.18em] text-[var(--brand-600)]">
            WORKSPACE
          </div>
          <h1 className="text-base font-semibold text-[var(--text-primary)]">SIB-CKG</h1>
          <p className="text-xs leading-5 text-[var(--text-muted)]">钠离子电池正极材料知识图谱增强研究平台</p>
        </div>

        <Button
          className="h-10 w-full justify-start rounded-xl bg-[var(--text-primary)] px-4 text-sm text-white shadow-[0_12px_24px_rgba(15,23,42,0.12)] hover:bg-slate-800"
          onClick={onNewConversation}
          size="md"
        >
          <Plus className="h-4 w-4" />
          新建对话
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        <div className="mb-3 flex items-center justify-between px-1">
          <div>
            <div className="text-xs font-semibold text-[var(--text-secondary)]">最近会话</div>
            <div className="mt-1 text-[11px] text-[var(--text-muted)]">保留你的研究上下文与检索轨迹</div>
          </div>
          <div className="rounded-full bg-[var(--workspace-panel-muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-muted)]">
            {conversations.length}
          </div>
        </div>
        {conversations.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-4 py-5 text-xs leading-5 text-[var(--text-muted)]">
            暂无对话记录。点击上方“新建对话”，即可直接进入当前主题的研究与追问流程。
          </p>
        ) : (
          <div className="space-y-2" role="listbox" aria-label="会话列表">
            {conversations.map((conversation) => {
              const isActive = activeConversationId === conversation.id

              return (
                <button
                  key={conversation.id}
                  aria-current={isActive ? 'page' : undefined}
                  aria-label={conversation.title}
                  aria-selected={isActive}
                  className={cn(
                    'group flex w-full items-center gap-3 rounded-2xl border px-3.5 py-3 text-left text-sm transition-all duration-200',
                    isActive
                      ? 'border-[var(--workspace-border-strong)] bg-[linear-gradient(180deg,#eff6ff_0%,#ffffff_100%)] text-[var(--text-primary)] shadow-[0_12px_28px_rgba(37,99,235,0.10)]'
                      : 'border-transparent bg-transparent text-[var(--text-secondary)] hover:border-[var(--workspace-border)] hover:bg-[var(--workspace-panel-muted)]',
                  )}
                  data-state={isActive ? 'active' : 'inactive'}
                  onClick={() => onConversationSelect(conversation.id)}
                  type="button"
                >
                  <div
                    className={cn(
                      'flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition-colors',
                      isActive
                        ? 'border-[var(--brand-100)] bg-[var(--brand-100)] text-[var(--brand-600)]'
                        : 'border-[var(--workspace-border)] bg-white text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]',
                    )}
                  >
                    <MessageSquareText className="h-4 w-4 shrink-0" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{conversation.title}</div>
                    <div className="mt-1 text-[11px] text-[var(--text-muted)]">{isActive ? '当前工作区' : '点击继续此对话'}</div>
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </div>

      <div className="border-t border-[var(--workspace-border)] px-4 pb-5 pt-4">
        <div className="mb-3 px-1">
          <div className="text-xs font-semibold text-[var(--text-secondary)]">分析工具</div>
          <div className="mt-1 text-[11px] text-[var(--text-muted)]">收进侧栏，按需打开辅助能力</div>
        </div>
        <SidebarTools activeToolKey={activeToolKey} onToolSelect={onToolSelect} />
      </div>
    </aside>
  )
}
