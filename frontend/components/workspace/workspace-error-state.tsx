import { AlertCircle, RefreshCw } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface WorkspaceErrorStateProps {
  title?: string
  message: string
  onRetry?: () => void
}

export function WorkspaceErrorState({
  title = '上下文加载失败',
  message,
  onRetry,
}: WorkspaceErrorStateProps) {
  return (
    <div className="rounded-[24px] border border-[var(--danger-500)]/25 bg-white p-4 shadow-[0_12px_28px_rgba(239,68,68,0.08)]">
      <div className="flex items-start gap-3 text-sm text-[var(--danger-500)]">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[var(--danger-500)]/10">
          <AlertCircle className="h-4 w-4" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{title}</p>
          <p className="mt-1 text-xs leading-6 text-[var(--text-secondary)]">{message}</p>
          {onRetry ? (
            <Button className="mt-3 rounded-xl" onClick={onRetry} size="sm" type="button" variant="outline">
              <RefreshCw className="h-3.5 w-3.5" />
              重试
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  )
}
