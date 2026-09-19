'use client'

import { ShieldCheck, ShieldAlert } from 'lucide-react'

import type { ContextTrustSection } from '@/features/research-result/mappers'

interface TrustPanelProps {
  section: ContextTrustSection | null
}

export function TrustPanel({ section }: TrustPanelProps) {
  if (!section) {
    return (
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-base)] p-3 shadow-sm">
        <p className="text-sm font-medium text-[var(--text-primary)]">可信度</p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">暂无可信度评估结果</p>
      </section>
    )
  }

  const isSupported = section.answerSupported

  return (
    <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-base)] p-3 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium text-[var(--text-primary)]">可信度</p>
        <span className="text-sm font-semibold text-[var(--text-secondary)]">{section.percentage}%</span>
      </div>

      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[var(--surface-muted)]">
        <div
          className="h-full rounded-full bg-[var(--brand-600)]"
          style={{ width: `${section.percentage}%` }}
        />
      </div>

      <div className="mt-2 flex items-start gap-2 text-xs text-[var(--text-secondary)]">
        {isSupported ? (
          <ShieldCheck className="mt-0.5 h-3.5 w-3.5 text-[var(--brand-600)]" />
        ) : (
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 text-[#f59e0b]" />
        )}
        <p>{section.recommendation}</p>
      </div>
    </section>
  )
}
