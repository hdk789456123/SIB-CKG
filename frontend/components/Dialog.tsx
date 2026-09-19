'use client'

import { ReactNode } from 'react'
import { X } from 'lucide-react'

interface Props {
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  icon?: ReactNode
  wide?: boolean
  children: ReactNode
}

export function Dialog({ open, onClose, title, subtitle, icon, wide, children }: Props) {
  if (!open) return null

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center px-4 py-6 md:px-6 md:py-8">
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-slate-950/18 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <div
        data-dialog-panel
        data-surface="solid"
        className={`dialog-content relative flex max-h-[88vh] w-full flex-col overflow-hidden rounded-[28px] border border-[var(--workspace-border)] bg-white shadow-[var(--workspace-shadow-lg)] ${wide ? 'max-w-[1180px]' : 'max-w-[760px]'} animate-[scale-in_0.25s_ease-out]`}
      >
        <div className="flex items-center justify-between border-b border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)]/90 px-7 py-5 shrink-0">
          <div className="flex items-center gap-3">
            {icon}
            <div>
              <h2 className="text-base font-semibold tracking-tight text-[var(--text-primary)]">{title}</h2>
              {subtitle ? <p className="mt-1 text-xs text-[var(--text-muted)]">{subtitle}</p> : null}
            </div>
          </div>
          <button
            className="rounded-2xl border border-[var(--workspace-border)] bg-white p-2.5 text-[var(--text-muted)] shadow-sm transition hover:border-[var(--workspace-border-strong)] hover:text-[var(--text-primary)]"
            onClick={onClose}
            type="button"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto bg-white p-7">{children}</div>
      </div>
    </div>
  )
}
