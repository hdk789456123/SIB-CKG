'use client'

import { FileSearch, ListChecks } from 'lucide-react'

import { CitationPanel } from '@/components/panels/citation-panel'
import { TracePanel } from '@/components/panels/trace-panel'
import { TrustPanel } from '@/components/panels/trust-panel'
import { mapAgentResponseToContextSections } from '@/features/research-result/mappers'
import type { AgentResponse } from '@/lib/types'

interface ContextPanelProps {
  response: AgentResponse | null | undefined
}

export function ContextPanel({ response }: ContextPanelProps) {
  if (!response) {
    return (
      <aside className="space-y-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-base)] p-4 shadow-sm">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">上下文面板</h3>
        <p className="text-xs text-[var(--text-muted)]">回答完成后将在此显示计划、引用、可信度和轨迹。</p>
      </aside>
    )
  }

  const sections = mapAgentResponseToContextSections(response)

  return (
    <aside className="space-y-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-base)] p-3 shadow-sm">
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-soft)] px-3 py-2.5">
        <div className="flex items-center gap-2">
          <ListChecks className="h-4 w-4 text-[var(--brand-600)]" />
          <p className="text-sm font-medium text-[var(--text-primary)]">任务计划</p>
        </div>
        {sections.plan ? (
          <div className="mt-2 space-y-1.5 text-xs text-[var(--text-secondary)]">
            <p>任务类型：{sections.plan.taskTypeLabel}</p>
            <p>输出格式：{sections.plan.expectedOutputFormat}</p>
            <p>步骤数：{sections.plan.subTasks.length}</p>
          </div>
        ) : (
          <p className="mt-2 text-xs text-[var(--text-muted)]">暂无计划信息</p>
        )}
      </section>

      <CitationPanel section={sections.citations} />
      <TrustPanel section={sections.trust} />
      <TracePanel section={sections.traces} />

      <div className="flex items-center gap-1.5 px-1 text-[11px] text-[var(--text-muted)]">
        <FileSearch className="h-3.5 w-3.5" />
        可作为后续右侧工作区集成基础组件
      </div>
    </aside>
  )
}
