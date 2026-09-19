'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Search, Square, WandSparkles } from 'lucide-react'

import { Button } from '@/components/ui/button'

const MODE_OPTIONS = [
  { value: 'hybrid', label: 'Hybrid · 混合召回', hint: '平衡语义与关键词证据' },
  { value: 'dense', label: 'Dense · 向量检索', hint: '适合语义相近问题' },
  { value: 'bm25', label: 'BM25 · 关键词检索', hint: '适合术语与精确匹配' },
] as const

interface ChatComposerProps {
  loading: boolean
  onSubmit: (query: string, mode: string) => boolean
  onStop: () => void
}

export function ChatComposer({ loading, onSubmit, onStop }: ChatComposerProps) {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<string>('hybrid')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return

    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 420)}px`
  }, [query])

  const submit = () => {
    const trimmed = query.trim()
    if (!trimmed || loading) return

    const accepted = onSubmit(trimmed, mode)
    if (accepted) {
      setQuery('')
    }
  }

  return (
    <section className="flex h-full flex-col bg-white/84 px-6 py-5 backdrop-blur-xl">
      <div className="mx-auto flex h-full w-full max-w-5xl flex-col rounded-[28px] border border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] p-3 shadow-[var(--workspace-shadow-lg)]">
        <div className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-4 py-3">
          <div className="min-w-0">
            <div className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--brand-600)]">
              <WandSparkles className="h-3.5 w-3.5" />
              研究输入台
            </div>
            <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">输入问题后，系统会结合检索策略生成可溯源回答</p>
          </div>
          <div className="hidden items-center gap-2 rounded-full border border-[var(--workspace-border)] bg-white px-3 py-1.5 text-xs text-[var(--text-muted)] lg:inline-flex">
            <Search className="h-3.5 w-3.5 text-[var(--brand-600)]" />
            支持多轮追问与证据联动
          </div>
        </div>

        <div className="mt-3 overflow-hidden rounded-[24px] border border-[var(--workspace-border)] bg-white shadow-[0_14px_28px_rgba(15,23,42,0.06)]">
          <div className="px-5 pt-4">
            <p className="text-xs font-semibold tracking-wide text-[var(--text-secondary)]">研究问题</p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">可以直接输入材料体系、性能问题、对比任务或文献线索</p>
          </div>

          <textarea
            ref={textareaRef}
            className="min-h-[120px] max-h-[420px] w-full resize-none border-0 bg-transparent px-5 py-4 text-sm leading-7 text-[var(--text-primary)] outline-none placeholder:text-[var(--text-muted)]"
            onChange={(event) => {
              setQuery(event.target.value)
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                submit()
              }
            }}
            placeholder="请输入你的研究问题…"
            rows={1}
            value={query}
          />

          <div className="border-t border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] px-4 py-3">
            <div className="flex flex-col gap-3 xl:flex-row xl:items-end xl:justify-between">
              <div className="space-y-2">
                <div className="text-xs font-semibold text-[var(--text-secondary)]">检索策略</div>
                <div className="flex flex-wrap gap-2">
                  {MODE_OPTIONS.map((option) => (
                    <Button
                      aria-label={option.label}
                      key={option.value}
                      className={
                        mode === option.value
                          ? 'h-auto rounded-2xl border border-[var(--workspace-border-strong)] bg-[linear-gradient(180deg,#eff6ff_0%,#ffffff_100%)] px-3.5 py-2 text-left text-[var(--brand-600)] shadow-[0_8px_20px_rgba(37,99,235,0.10)]'
                          : 'h-auto rounded-2xl border border-[var(--workspace-border)] bg-white px-3.5 py-2 text-left text-[var(--text-secondary)] hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)]'
                      }
                      onClick={() => {
                        setMode(option.value)
                      }}
                      size="md"
                      type="button"
                      variant="outline"
                    >
                      <span className="block text-sm font-semibold">{option.label}</span>
                      <span className="block text-[11px] font-medium text-[var(--text-muted)]">{option.hint}</span>
                    </Button>
                  ))}
                </div>
              </div>

              {loading ? (
                <Button
                  className="h-11 rounded-2xl border-[var(--workspace-border)] bg-white px-4 text-[var(--text-secondary)]"
                  onClick={onStop}
                  type="button"
                  variant="outline"
                >
                  <Square className="h-4 w-4" />
                  停止
                </Button>
              ) : (
                <Button
                  className="h-11 rounded-2xl bg-[var(--text-primary)] px-5 text-white shadow-[0_14px_28px_rgba(15,23,42,0.14)] hover:bg-slate-800"
                  disabled={!query.trim()}
                  onClick={submit}
                  type="button"
                >
                  <ArrowUp className="h-4 w-4" />
                  发送
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>

      <p className="mt-3 text-center text-xs text-[var(--text-muted)]">Enter 发送 · Shift + Enter 换行 · 可拖动工作区分割线调整高度</p>
    </section>
  )
}
