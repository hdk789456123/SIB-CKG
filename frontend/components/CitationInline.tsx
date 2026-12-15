'use client'

import { useState } from 'react'
import { BookOpen, FileText, Table, ImageIcon, Sigma, ChevronDown, ChevronUp } from 'lucide-react'
import { Citation } from '@/lib/types'

const MODALITY_META: Record<string, { icon: React.ElementType; label: string; color: string }> = {
  text: { icon: FileText, label: '文本', color: 'text-[var(--brand-600)] bg-[var(--brand-100)] border-[var(--brand-100)]' },
  table: { icon: Table, label: '表格', color: 'text-emerald-700 bg-emerald-50 border-emerald-100' },
  figure_caption: { icon: ImageIcon, label: '图注', color: 'text-violet-700 bg-violet-50 border-violet-100' },
  figure: { icon: ImageIcon, label: '图像证据', color: 'text-violet-700 bg-violet-50 border-violet-100' },
  figure_group: { icon: ImageIcon, label: '图组', color: 'text-violet-700 bg-violet-50 border-violet-100' },
  image: { icon: ImageIcon, label: '图片', color: 'text-violet-700 bg-violet-50 border-violet-100' },
  equation: { icon: Sigma, label: '公式', color: 'text-amber-700 bg-amber-50 border-amber-100' },
}

interface Props {
  citations: Citation[]
  defaultOpen?: boolean
}

function formatCitationMeta(citation: Citation): string {
  const anchors = [
    citation.modality ?? 'text',
    citation.section ?? 'root',
    citation.page != null ? `p.${citation.page}` : null,
    citation.table_id ?? null,
    citation.figure_id ?? null,
    citation.visual_sample_id ? `sample: ${citation.visual_sample_id}` : null,
    citation.panel_id ?? citation.panel_label ?? null,
    citation.paper_id ? `paper: ${citation.paper_id}` : null,
    citation.chunk_id ? `chunk: ${citation.chunk_id}` : null,
    citation.evidence_id ? `evidence: ${citation.evidence_id}` : null,
    citation.doi ? `DOI: ${citation.doi}` : null,
    citation.aggregate_id ? '图谱派生统计' : null,
    citation.aggregate_n != null ? `${citation.aggregate_n} 条测量记录` : null,
    citation.aggregate_paper_count != null ? `${citation.aggregate_paper_count} 篇来源` : null,
    citation.aggregate_complete_source_snapshot_bound === false ? '查询结果自洽校验，未绑定完整图快照' : null,
    citation.data_origin === 'legacy_regex' ? '正则抽取候选' : null,
    citation.claim_support === 'not_assessed' ? '来源主张未审核' : null,
    citation.reading_confidence === 'low' ? '低置信度图像证据' : null,
    citation.visual_validation_status === 'unvalidated' ? '模型描述未人工验证' : null,
    citation.model_predicted_type ? `模型图类型: ${citation.model_predicted_type}` : null,
    citation.model ? `模型: ${citation.model}` : null,
    citation.prompt_version ? `提示版本: ${citation.prompt_version}` : null,
    citation.numeric_use_allowed === false ? '不可作为实验数值' : null,
  ].filter(Boolean)

  return anchors.join(' · ')
}

function resolveCitationDisplayName(citation: Citation): string {
  return (
    citation.display_name?.trim()
    || citation.source_title?.trim()
    || citation.source_name?.trim()
    || citation.original_source_name?.trim()
    || 'Unknown'
  )
}

export function CitationInline({ citations, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen)

  if (citations.length === 0) return null

  return (
    <div className="overflow-hidden rounded-[24px] border border-[var(--workspace-border)] bg-white shadow-[0_12px_28px_rgba(15,23,42,0.05)]">
      <button
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center gap-2.5 px-4 py-3.5 text-left transition hover:bg-[var(--workspace-panel-muted)]"
      >
        <BookOpen className="h-4 w-4 shrink-0 text-[var(--brand-600)]" />
        <span className="flex-1 text-sm font-semibold text-[var(--text-primary)]">引用来源</span>
        <span className="rounded-full bg-[var(--workspace-panel-muted)] px-2.5 py-1 text-[11px] font-semibold text-[var(--text-secondary)]">
          {citations.length}
        </span>
        {open ? <ChevronUp className="h-3.5 w-3.5 text-[var(--text-muted)]" /> : <ChevronDown className="h-3.5 w-3.5 text-[var(--text-muted)]" />}
      </button>

      {open && (
        <div className="space-y-2 border-t border-[var(--workspace-border)] px-4 pb-4 pt-3">
          {citations.map((c, i) => {
            const m = MODALITY_META[c.modality ?? 'text'] ?? MODALITY_META['text']
            const Icon = m.icon
            const displayName = resolveCitationDisplayName(c)
            return (
              <div
                key={`${displayName}-${i}`}
                className="flex items-start gap-3 rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-3"
              >
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[var(--brand-100)] bg-[var(--brand-100)] text-[10px] font-bold text-[var(--brand-600)]">
                  {i + 1}
                </span>
                <div className="min-w-0 flex-1 text-xs">
                  <div className="truncate font-medium text-[var(--text-primary)]">{displayName}</div>
                  <div className="mt-1 flex items-center gap-1.5 text-[var(--text-muted)]">
                    <Icon className="h-3 w-3 shrink-0" />
                    <span className="min-w-0 break-words">{formatCitationMeta(c)}</span>
                  </div>
                </div>
                <span className={`shrink-0 rounded-full border px-2 py-1 text-[10px] font-semibold ${m.color}`}>
                  {m.label}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
