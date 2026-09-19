'use client'

import { Beaker, Sparkles, Search, Scale, FileText, ClipboardList } from 'lucide-react'

const EXAMPLES = [
  { text: '比较普鲁士蓝和层状氧化物在钠离子电池中的倍率性能', icon: Scale },
  { text: 'NASICON 型正极材料的容量保持率有哪些代表性数据？', icon: Search },
  { text: '总结钠离子电池电解液研究的主要方向与关键材料', icon: ClipboardList },
  { text: 'P2型层状氧化物的结构稳定性与循环性能综述', icon: FileText },
]

interface Props {
  onSelectExample: (query: string) => void
}

export function WelcomeScreen({ onSelectExample }: Props) {
  return (
    <div className="flex-1 flex items-center justify-center px-8">
      <div className="max-w-[600px] w-full animate-[fade-up_0.5s_ease-out]">
        <div className="text-center mb-10">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-accent/20 to-blue/15 border border-accent/20 mb-5">
            <Beaker className="w-8 h-8 text-accent" />
          </div>
          <h1 className="text-2xl font-bold text-text mb-2">
            SIB-CKG 研究助手
          </h1>
          <p className="text-sm text-muted leading-relaxed max-w-[420px] mx-auto">
            面向钠离子电池材料研发的智能研究工作台。支持多模态混合检索、LangGraph Agent 推理与可溯源验证。
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {EXAMPLES.map((ex, i) => {
            const Icon = ex.icon
            return (
              <button
                key={i}
                onClick={() => onSelectExample(ex.text)}
                className="group flex items-start gap-3 p-4 rounded-xl border border-line bg-panel hover:border-accent/30 hover:bg-panel-soft transition text-left"
              >
                <div className="w-8 h-8 rounded-lg bg-accent-dim border border-accent-border flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                  <Icon className="w-4 h-4 text-accent" />
                </div>
                <span className="text-xs text-text-dim group-hover:text-text transition leading-relaxed">
                  {ex.text}
                </span>
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-3 justify-center mt-8">
          <div className="flex items-center gap-1.5 text-[11px] text-muted">
            <Sparkles className="w-3.5 h-3.5 text-accent" />
            <span>点击示例或在下方输入你的研究问题</span>
          </div>
        </div>
      </div>
    </div>
  )
}
