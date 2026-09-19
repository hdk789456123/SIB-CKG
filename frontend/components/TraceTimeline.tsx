'use client'

import type { ElementType } from 'react'
import { useState } from 'react'
import { Activity, AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Clock3 } from 'lucide-react'

import { mapAgentResponseToContextSections, type ContextTraceSection } from '@/features/research-result/mappers'
import type { AgentResponse, TraceStatus } from '@/lib/types'

interface Props {
  data: AgentResponse | ContextTraceSection
  defaultOpen?: boolean
}

function resolveTraceSection(data: AgentResponse | ContextTraceSection): ContextTraceSection {
  if ('traces' in data) {
    return mapAgentResponseToContextSections(data).traces
  }
  return data
}

function statusMeta(status: TraceStatus): { label: string; icon: ElementType; color: string } {
  if (status === 'completed') {
    return { label: '已完成', icon: CheckCircle2, color: 'text-[var(--brand-600)]' }
  }
  if (status === 'warning') {
    return { label: '需关注', icon: AlertTriangle, color: 'text-[#f59e0b]' }
  }
  return { label: '进行中', icon: Clock3, color: 'text-[var(--text-muted)]' }
}

export function TraceTimeline({ data, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const traceSection = resolveTraceSection(data)

  return (
    <section className="overflow-hidden rounded-[24px] border border-[var(--workspace-border)] bg-white shadow-[0_12px_28px_rgba(15,23,42,0.05)]">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center gap-2 px-4 py-3.5 text-left"
      >
        <Activity className="h-4 w-4 text-[var(--brand-600)]" />
        <span className="flex-1 text-sm font-semibold text-[var(--text-primary)]">执行轨迹</span>
        <span className="rounded-full bg-[var(--workspace-panel-muted)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
          {traceSection.summary.total}
        </span>
        {open ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
      </button>

      {open ? (
        <div className="space-y-2 border-t border-[var(--workspace-border)] px-4 py-4">
          <p className="text-xs text-[var(--text-muted)]">
            完成 {traceSection.summary.completed} · 告警 {traceSection.summary.warning} · 待处理 {traceSection.summary.pending}
          </p>
          <ol className="space-y-2">
            {traceSection.items.map((item) => {
              const meta = statusMeta(item.status)
              const Icon = meta.icon

              return (
                <li key={item.id} className="rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-3 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-medium text-[var(--text-primary)]">
                      {item.index}. {item.name}
                    </p>
                    <span className={`inline-flex items-center gap-1 text-[11px] ${meta.color}`}>
                      <Icon className="h-3.5 w-3.5" />
                      {meta.label}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-5 text-[var(--text-secondary)]">{item.detail}</p>
                </li>
              )
            })}
          </ol>
        </div>
      ) : null}
    </section>
  )
}
