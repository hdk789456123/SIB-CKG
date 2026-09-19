'use client'

import { useState, useRef, useEffect } from 'react'
import { Send, Loader2, ArrowUp } from 'lucide-react'

const MODES = [
  { value: 'hybrid', label: 'Hybrid', desc: '稠密+BM25 混合检索' },
  { value: 'dense',  label: 'Dense',  desc: '纯向量语义检索' },
  { value: 'bm25',   label: 'BM25',   desc: '纯关键词稀疏检索' },
]

interface Props {
  onSubmit: (query: string, mode: string) => void
  loading: boolean
  onCancel?: () => void
}

export function ChatInput({ onSubmit, loading, onCancel }: Props) {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('hybrid')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 200) + 'px'
  }, [query])

  const handleSubmit = () => {
    if (!query.trim() || loading) return
    onSubmit(query.trim(), mode)
    setQuery('')
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  return (
    <div className="border-t border-line bg-bg/80 backdrop-blur-lg">
      <div className="max-w-[800px] mx-auto px-4 py-4">
        <div className="relative rounded-2xl border border-line bg-panel shadow-lg shadow-black/10 focus-within:border-accent/40 focus-within:shadow-accent/5 transition-all">
          <textarea
            ref={textareaRef}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入你的研究问题..."
            rows={1}
            className="w-full min-h-[52px] max-h-[200px] rounded-2xl bg-transparent text-text text-sm px-4 pt-3.5 pb-12 resize-none outline-none placeholder:text-muted/60"
          />
          <div className="absolute bottom-2 left-2 right-2 flex items-center justify-between">
            <div className="flex gap-1">
              {MODES.map(m => (
                <button
                  key={m.value}
                  onClick={() => setMode(m.value)}
                  title={m.desc}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition ${
                    mode === m.value
                      ? 'bg-accent-dim text-accent border border-accent-border'
                      : 'text-muted hover:text-text-dim hover:bg-panel-soft border border-transparent'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              {loading && onCancel && (
                <button
                  onClick={onCancel}
                  className="px-3 py-1.5 rounded-lg text-[11px] font-medium text-red bg-red-dim border border-red/20 hover:bg-red/15 transition"
                >
                  停止
                </button>
              )}
              <button
                disabled={loading || !query.trim()}
                onClick={handleSubmit}
                className="w-8 h-8 rounded-xl flex items-center justify-center bg-accent text-bg hover:bg-accent/90 disabled:opacity-30 disabled:cursor-not-allowed transition-all hover:scale-105 active:scale-95"
              >
                {loading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <ArrowUp className="w-4 h-4" />
                )}
              </button>
            </div>
          </div>
        </div>
        <div className="text-center mt-2">
          <span className="text-[10px] text-muted/40">Enter 发送 · Shift+Enter 换行 · 检索模式: {MODES.find(m => m.value === mode)?.desc}</span>
        </div>
      </div>
    </div>
  )
}
