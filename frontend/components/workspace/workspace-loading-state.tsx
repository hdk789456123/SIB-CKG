import { Loader2 } from 'lucide-react'

interface WorkspaceLoadingStateProps {
  title?: string
  description?: string
}

export function WorkspaceLoadingState({
  title = '正在更新上下文',
  description = '正在整理本轮回答相关信息，请稍候…',
}: WorkspaceLoadingStateProps) {
  return (
    <div className="rounded-[24px] border border-[var(--workspace-border)] bg-white p-4 shadow-[0_12px_28px_rgba(15,23,42,0.05)]">
      <div className="flex items-start gap-3 text-sm text-[var(--text-secondary)]">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[var(--workspace-panel-muted)]">
          <Loader2 className="h-4 w-4 animate-spin text-[var(--brand-600)]" />
        </div>
        <div>
          <p className="font-semibold text-[var(--text-primary)]">{title}</p>
          <p className="mt-1 text-xs leading-6 text-[var(--text-muted)]">{description}</p>
        </div>
      </div>
    </div>
  )
}
