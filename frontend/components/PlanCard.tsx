'use client'

import { useState } from 'react'
import { ChevronDown, ChevronUp, ListChecks } from 'lucide-react'

import type { AgentResponse } from '@/lib/types'

type PlanData = AgentResponse['plan']

const TASK_TYPE_LABEL: Record<string, string> = {
  fact_qa: '事实问答',
  comparison: '对比分析',
  summary: '摘要总结',
  report: '报告生成',
}

interface Props {
  plan: PlanData
  taskType?: string
  defaultOpen?: boolean
}

export function PlanCard({ plan, taskType, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const taskLabel = taskType ? TASK_TYPE_LABEL[taskType] ?? taskType : null

  return (
    <section className="overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-base)] shadow-sm">
      <button
        type="button"
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-3.5 py-3 text-left"
        onClick={() => setOpen((prev) => !prev)}
      >
        <ListChecks className="h-4 w-4 text-[var(--brand-600)]" />
        <span className="flex-1 text-sm font-medium text-[var(--text-primary)]">任务规划</span>
        {taskLabel ? (
          <span className="rounded-full bg-[var(--surface-muted)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]">{taskLabel}</span>
        ) : null}
        {open ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
      </button>

      {open ? (
        <div className="space-y-3 border-t border-[var(--border-subtle)] px-3.5 py-3">
          <div className="flex flex-wrap gap-1.5">
            <span className="rounded-full bg-[var(--surface-soft)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]">
              输出：{plan.expected_output_format}
            </span>
            {plan.retrieval_focus.map((focus) => (
              <span
                key={focus}
                className="rounded-full border border-[var(--border-subtle)] bg-[var(--surface-base)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]"
              >
                {focus}
              </span>
            ))}
          </div>

          {plan.entities.length ? (
            <div>
              <p className="text-[11px] font-medium text-[var(--text-secondary)]">识别实体</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {plan.entities.map((entity) => (
                  <span key={entity} className="rounded-full bg-[var(--surface-soft)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]">
                    {entity}
                  </span>
                ))}
              </div>
            </div>
          ) : null}

          {plan.sub_tasks.length ? (
            <ol className="space-y-2">
              {plan.sub_tasks.map((task, index) => (
                <li key={`${task}-${index}`} className="flex gap-2 text-xs text-[var(--text-secondary)]">
                  <span className="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[var(--surface-muted)] text-[10px] font-medium text-[var(--text-primary)]">
                    {index + 1}
                  </span>
                  <span>{task}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">
              暂无拆解步骤
            </p>
          )}
        </div>
      ) : null}
    </section>
  )
}
