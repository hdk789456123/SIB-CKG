'use client'

import { useState, useCallback } from 'react'
import { BarChart3, Play, Loader2, X, ChevronDown, ChevronUp } from 'lucide-react'
import { Dialog } from '@/components/Dialog'
import { useEvalReport } from '@/features/tools/eval/hooks/use-eval-report'

type EvalStatus = 'idle' | 'running' | 'done' | 'error'

function scoreColor(v: number): string {
  if (v >= 0.8) return 'text-emerald-600'
  if (v >= 0.6) return 'text-amber-600'
  return 'text-rose-600'
}

function scoreBg(v: number): string {
  if (v >= 0.8) return 'bg-emerald-500'
  if (v >= 0.6) return 'bg-amber-500'
  return 'bg-rose-500'
}

function MetricCard({ label, value, desc }: { label: string; value: number; desc: string }) {
  const pct = Math.round(value * 100)
  return (
    <div className="min-w-[130px] flex-1 space-y-1.5 rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-4">
      <div className="text-xs text-[var(--text-muted)]">{label}</div>
      <div className={`text-2xl font-extrabold leading-none ${scoreColor(value)}`}>
        {pct}<span className="text-sm font-normal">%</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-white">
        <div className={`h-full rounded-full ${scoreBg(value)} transition-all duration-600`} style={{ width: `${pct}%` }} />
      </div>
      <div className="text-[10px] text-[var(--text-muted)]">{desc}</div>
    </div>
  )
}

interface Props {
  open: boolean
  onClose: () => void
}

export function EvalDialog({ open, onClose }: Props) {
  const [mode, setMode] = useState('hybrid')
  const [useLlm, setUseLlm] = useState<boolean | null>(null)
  const [showDetail, setShowDetail] = useState(false)

  const { status, report, errorMessage, isRunning, runEval } = useEvalReport({ enabled: open })

  const handleRun = useCallback(async () => {
    try {
      await runEval({
        mode: mode === 'auto' ? null : mode,
        use_llm: useLlm,
      })
    } catch {
      // error state is handled in useEvalReport
    }
  }, [mode, useLlm, runEval])

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="RAGAS 评测"
      subtitle="运行 Benchmark 并计算 RAGAS 四项指标"
      icon={<BarChart3 className="h-5 w-5 text-[var(--brand-600)]" />}
      wide
    >
      <div className="space-y-4">
        <div className="flex gap-2.5 items-center flex-wrap">
          <select value={mode} onChange={e => setMode(e.target.value)} disabled={isRunning}
            className="rounded-xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2.5 py-2 text-xs text-[var(--text-primary)] disabled:opacity-40">
            <option value="hybrid">🔀 hybrid（混合）</option>
            <option value="dense">🔍 dense（向量）</option>
            <option value="bm25">📝 bm25（关键词）</option>
          </select>
          <select
            value={useLlm === null ? 'auto' : useLlm ? 'llm' : 'keyword'}
            onChange={e => { const v = e.target.value; setUseLlm(v === 'auto' ? null : v === 'llm') }}
            disabled={isRunning}
            className="rounded-xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2.5 py-2 text-xs text-[var(--text-primary)] disabled:opacity-40">
            <option value="auto">🤖 自动</option>
            <option value="llm">✨ 强制 LLM 评分</option>
            <option value="keyword">⚡ 关键词近似</option>
          </select>
          <button onClick={() => void handleRun()} disabled={isRunning}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--text-primary)] px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40">
            {isRunning ? <><Loader2 className="h-3.5 w-3.5 animate-spin" /> 评测中…</> : <><Play className="h-3.5 w-3.5" /> 开始评测</>}
          </button>
        </div>

        {status !== 'running' && errorMessage && (
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--danger-500)]/20 bg-[var(--danger-500)]/5 p-3 text-xs text-[var(--danger-500)]">
            <X className="h-3.5 w-3.5 shrink-0" /> {errorMessage}
          </div>
        )}

        {status === 'running' && (
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--brand-100)] bg-[var(--brand-100)]/60 p-3 text-xs text-[var(--brand-600)]">
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" /> 正在运行 RAGAS 评测…（每 2s 自动刷新）
          </div>
        )}

        {report && (
          <>
            <div className="text-xs text-[var(--text-muted)]">
              模式：<strong className="text-[var(--text-secondary)]">{report.mode}</strong> ·
              评分：<strong className="text-[var(--text-secondary)]">{report.llm_used ? 'LLM' : '关键词近似'}</strong> ·
              {report.total_questions} 题 · {report.elapsed_total_s}s
            </div>
            <div className="flex gap-2.5 flex-wrap">
              <MetricCard label="Faithfulness" value={report.faithfulness} desc="答案是否忠实于检索内容" />
              <MetricCard label="Answer Relevancy" value={report.answer_relevancy} desc="答案是否切题" />
              <MetricCard label="Context Precision" value={report.context_precision} desc="检索内容是否精准" />
              <MetricCard label="Context Recall" value={report.context_recall} desc="关键信息是否被检索覆盖" />
            </div>

            <button onClick={() => setShowDetail(v => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--workspace-border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] transition hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)]">
              {showDetail ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
              {showDetail ? '收起明细' : '展开逐题明细'}
            </button>

            {showDetail && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-[var(--workspace-panel-muted)]">
                      {['#', '问题', 'Faith.', 'Relev.', 'Prec.', 'Recall', '耗时'].map(h => (
                        <th key={h} className="whitespace-nowrap border-b border-[var(--workspace-border)] px-2.5 py-2 text-left font-semibold text-[var(--text-muted)]">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {report.rows.map((row, i) => (
                      <tr key={i} className="border-b border-[var(--workspace-border)]">
                        <td className="px-2.5 py-2 text-[var(--text-muted)]">{i + 1}</td>
                        <td className="px-2.5 py-2 max-w-[240px]">
                          <div className="leading-snug text-[var(--text-secondary)]">{row.question.slice(0, 80)}{row.question.length > 80 ? '…' : ''}</div>
                        </td>
                        {[row.faithfulness, row.answer_relevancy, row.context_precision, row.context_recall].map((v, j) => (
                          <td key={j} className={`px-2.5 py-2 font-semibold ${scoreColor(v)}`}>{(v * 100).toFixed(0)}%</td>
                        ))}
                        <td className="px-2.5 py-2 text-[var(--text-muted)]">{row.elapsed_s}s</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}

        {(status as EvalStatus) === 'idle' && !report && (
          <div className="py-8 text-center text-sm text-[var(--text-muted)]">
            选择检索模式后点击「开始评测」，系统将自动运行 Benchmark 并计算 RAGAS 四项指标。
          </div>
        )}
      </div>
    </Dialog>
  )
}
