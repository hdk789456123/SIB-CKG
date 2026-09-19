'use client'

import { useState } from 'react'
import { Activity, ChevronDown, ChevronUp } from 'lucide-react'

import type { ContextTraceSection } from '@/features/research-result/mappers'

interface TracePanelProps {
  section: ContextTraceSection
  defaultOpen?: boolean
}

function statusLabel(status: 'completed' | 'warning' | 'pending'): string {
  if (status === 'completed') return '已完成'
  if (status === 'warning') return '需关注'
  return '进行中'
}

export function TracePanel({ section, defaultOpen = false }: TracePanelProps) {
  const [open, setOpen] = useState(defaultOpen)

  return (
    <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-base)] shadow-sm">
      <button
        type="button"
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-3 py-2.5 text-left"
        onClick={() => setOpen((prev) => !prev)}
      >
        <Activity className="h-4 w-4 text-[var(--brand-600)]" />
        <span className="flex-1 text-sm font-medium text-[var(--text-primary)]">执行轨迹</span>
        <span className="rounded-full bg-[var(--surface-muted)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]">
          {section.summary.total}
        </span>
        {open ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
      </button>

      {open ? (
        <div className="space-y-2 border-t border-[var(--border-subtle)] px-3 py-3">
          <p className="text-xs text-[var(--text-muted)]">
            完成 {section.summary.completed} · 告警 {section.summary.warning} · 待处理 {section.summary.pending}
          </p>
          <ol className="space-y-2">
            {section.items.map((item) => (
              <li key={item.id} className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-soft)] px-2.5 py-2">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-medium text-[var(--text-primary)]">
                    {item.index}. {item.name}
                  </p>
                  <span className="text-[11px] text-[var(--text-muted)]">{statusLabel(item.status)}</span>
                </div>
                <p className="mt-1 text-[11px] text-[var(--text-secondary)]">{item.detail}</p>
              </li>
            ))}
          </ol>
        </div>
      ) : null}
    </section>
  )
}
