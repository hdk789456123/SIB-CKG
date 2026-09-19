'use client'

import { useMemo, useState } from 'react'
import { BookText, ChevronDown, ChevronUp, FileText } from 'lucide-react'

import type { ContextCitationSection } from '@/features/research-result/mappers'

interface CitationPanelProps {
  section: ContextCitationSection
  defaultOpen?: boolean
}

export function CitationPanel({ section, defaultOpen = true }: CitationPanelProps) {
  const [open, setOpen] = useState(defaultOpen)

  const modalitySummary = useMemo(
    () =>
      section.summary.modalities
        .map((item) => `${item.modality} × ${item.count}`)
        .join(' · '),
    [section.summary.modalities],
  )

  return (
    <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-base)] shadow-sm">
      <button
        type="button"
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-3 py-2.5 text-left"
        onClick={() => setOpen((prev) => !prev)}
      >
        <BookText className="h-4 w-4 text-[var(--brand-600)]" />
        <span className="flex-1 text-sm font-medium text-[var(--text-primary)]">引用证据</span>
        <span className="rounded-full bg-[var(--surface-muted)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]">
          {section.summary.total}
        </span>
        {open ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
      </button>

      {open ? (
        <div className="space-y-2 border-t border-[var(--border-subtle)] px-3 py-3">
          {modalitySummary ? <p className="text-xs text-[var(--text-muted)]">{modalitySummary}</p> : null}

          {section.items.length ? (
            <ul className="space-y-2">
              {section.items.map((item) => (
                <li key={item.id} className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-soft)] px-2.5 py-2">
                  <p className="text-xs font-medium text-[var(--text-primary)]">[{item.index}] {item.sourceName}</p>
                  <p className="mt-1 text-[11px] text-[var(--text-muted)]">{item.locationLabel}</p>
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-dashed border-[var(--border-subtle)] px-2.5 py-3 text-xs text-[var(--text-muted)]">
              <FileText className="h-3.5 w-3.5" />
              暂无引用证据
            </div>
          )}
        </div>
      ) : null}
    </section>
  )
}
