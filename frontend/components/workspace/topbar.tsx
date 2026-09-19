import type { ReactNode } from 'react'
import { Sparkles } from 'lucide-react'

interface TopbarProps {
  title: string
  subtitle?: string
  actions?: ReactNode
}

export function Topbar({ title, subtitle, actions }: TopbarProps) {
  return (
    <header className="border-b border-[var(--workspace-border)] bg-white/88 px-6 py-4 backdrop-blur-xl">
      <div className="flex items-start justify-between gap-4 rounded-2xl border border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] px-5 py-4 shadow-[var(--workspace-shadow-md)]">
        <div className="min-w-0">
          <div className="mb-2 inline-flex items-center gap-2 rounded-full bg-[var(--workspace-panel-muted)] px-2.5 py-1 text-[11px] font-semibold text-[var(--brand-600)]">
            <Sparkles className="h-3.5 w-3.5" />
            主工作区
          </div>
          <h2 className="truncate text-lg font-semibold tracking-tight text-[var(--text-primary)]">{title}</h2>
          {subtitle ? <p className="mt-1 text-sm text-[var(--text-muted)]">{subtitle}</p> : null}
        </div>
        {actions ? <div className="shrink-0 self-center">{actions}</div> : null}
      </div>
    </header>
  )
}
