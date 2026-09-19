import { Bot, ListChecks } from 'lucide-react'

import { MdRenderer } from '@/components/MdRenderer'
import type { StreamingPlan } from '@/features/chat/hooks/use-chat-stream'
import type { ChatMessageRecord } from '@/features/conversations/types'
import type { AgentResponse, MaterialData } from '@/lib/types'

interface ChatMessageAssistantProps {
  message?: ChatMessageRecord
  loading?: boolean
  streamingText?: string
  streamingPlan?: StreamingPlan | null
}

function resolveAnswerContent(message?: ChatMessageRecord, streamingText = ''): string {
  if (message?.response) {
    if ('answer' in message.response.result) {
      return message.response.result.answer
    }

    return message.response.result.summary ?? message.content
  }

  return message?.content ?? streamingText
}

function renderStructuredResult(response: AgentResponse) {
  if ('answer' in response.result) {
    return <MdRenderer text={response.result.answer} />
  }

  const result = response.result as {
    summary?: string
    comparison_points?: string[]
    materials?: MaterialData[]
  }
  const points = result.comparison_points ?? []
  const materials = result.materials ?? []

  return (
    <div className="space-y-2.5">
      {result.summary ? <MdRenderer text={result.summary} /> : null}

      {points.length ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-soft)] p-2.5">
          <p className="text-[11px] font-medium text-[var(--text-secondary)]">对比要点</p>
          <ul className="mt-1.5 space-y-1">
            {points.map((point, index) => (
              <li key={`${point}-${index}`} className="text-xs text-[var(--text-secondary)]">
                • <MdRenderer text={point} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {materials.length ? (
        <div className="space-y-1.5">
          <p className="text-[11px] font-medium text-[var(--text-secondary)]">材料对比数据</p>
          {materials.map((material) => (
            <div key={material.name} className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-soft)] p-2.5">
              <p className="text-xs font-medium text-[var(--text-primary)]">{material.name}</p>
              {material.records.map((record, index) => (
                <p key={`${material.name}-${index}`} className="mt-1 text-[11px] text-[var(--text-secondary)]">
                  容量 {record.max_capacity_mAh_g ?? '-'} mAh/g · 保持率 {record.best_retention_pct ?? '-'}% · 循环 {record.max_cycle_count ?? '-'}
                </p>
              ))}
            </div>
          ))}
        </div>
      ) : null}

      {!result.summary && !points.length && !materials.length ? (
        <pre className="whitespace-pre-wrap break-words text-xs text-[var(--text-secondary)]">{JSON.stringify(response.result, null, 2)}</pre>
      ) : null}
    </div>
  )
}

function taskTypeLabel(taskType?: string): string | null {
  if (!taskType) return null
  if (taskType === 'fact_qa') return '事实问答'
  if (taskType === 'comparison') return '对比分析'
  if (taskType === 'summary') return '摘要总结'
  if (taskType === 'report') return '报告生成'
  return taskType
}

export function ChatMessageAssistant({
  message,
  loading = false,
  streamingText = '',
  streamingPlan = null,
}: ChatMessageAssistantProps) {
  const planFromResponse = message?.response?.plan
  const effectivePlan = planFromResponse
    ? { ...planFromResponse, task_type: message?.response?.task_type }
    : streamingPlan

  const content = resolveAnswerContent(message, streamingText)
  const planLabel = taskTypeLabel(effectivePlan?.task_type)
  const previewSteps = effectivePlan?.sub_tasks?.slice(0, 2) ?? []

  return (
    <article className="flex justify-start gap-3">
      <div className="mt-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border border-[var(--workspace-border)] bg-white shadow-[0_8px_20px_rgba(15,23,42,0.05)]">
        <Bot className="h-4 w-4 text-[var(--brand-600)]" />
      </div>

      <div className="w-full max-w-4xl space-y-2">
        <div className="flex items-center gap-2 pl-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-muted)]">
          <span>SIB-CKG</span>
          <span className="h-1 w-1 rounded-full bg-[var(--workspace-border-strong)]" />
          <span>{loading && !message ? '生成中' : '研究回答'}</span>
        </div>

        {effectivePlan ? (
          <section className="rounded-2xl border border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] px-4 py-3 shadow-[0_10px_26px_rgba(15,23,42,0.05)]">
            <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <ListChecks className="h-3.5 w-3.5 text-[var(--brand-600)]" />
              <span>{planLabel ? `任务规划 · ${planLabel}` : '任务规划'}</span>
              <span className="rounded-full bg-[var(--workspace-panel-muted)] px-2 py-0.5 text-[10px] text-[var(--text-muted)]">
                {effectivePlan.expected_output_format}
              </span>
            </div>
            {previewSteps.length ? (
              <ol className="mt-3 space-y-1.5">
                {previewSteps.map((step, index) => (
                  <li key={`${step}-${index}`} className="text-xs text-[var(--text-secondary)]">
                    {index + 1}. {step}
                  </li>
                ))}
              </ol>
            ) : null}
          </section>
        ) : null}

        <section className="rounded-[24px] rounded-bl-md border border-[var(--workspace-border)] bg-white px-5 py-4 text-sm text-[var(--text-primary)] shadow-[0_16px_36px_rgba(15,23,42,0.06)]">
          {message?.response ? renderStructuredResult(message.response) : null}
          {!message?.response && content ? <MdRenderer streaming={loading && !message} text={content} /> : null}
          {loading && !content ? <p className="text-sm text-[var(--text-muted)]">正在生成回答…</p> : null}
        </section>

        {message ? (
          <p className="pl-1 text-[10px] text-[var(--text-muted)]">
            {new Date(message.timestamp).toLocaleTimeString('zh-CN', {
              hour: '2-digit',
              minute: '2-digit',
            })}
          </p>
        ) : null}
      </div>
    </article>
  )
}
