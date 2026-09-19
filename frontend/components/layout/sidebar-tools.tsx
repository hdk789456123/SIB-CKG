import { BarChart3, Brain, ImageIcon, Network } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export type SidebarToolKey = 'graph' | 'image-search' | 'memory' | 'evaluation'

export interface SidebarToolItem {
  key: SidebarToolKey
  label: string
  icon: typeof Network
  helper: string
}

export const SIDEBAR_TOOLS: SidebarToolItem[] = [
  { key: 'graph', label: '知识图谱', icon: Network, helper: '关系浏览' },
  { key: 'image-search', label: '以图搜图', icon: ImageIcon, helper: '相似检索' },
  { key: 'memory', label: '长期记忆', icon: Brain, helper: '会话沉淀' },
  { key: 'evaluation', label: 'RAGAS 评估', icon: BarChart3, helper: '质量分析' },
]

interface SidebarToolsProps {
  activeToolKey?: SidebarToolKey | null
  onToolSelect: (key: SidebarToolKey) => void
}

export function SidebarTools({ activeToolKey = null, onToolSelect }: SidebarToolsProps) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {SIDEBAR_TOOLS.map((tool) => {
        const Icon = tool.icon
        const isActive = activeToolKey === tool.key

        return (
          <Button
            key={tool.key}
            aria-label={tool.label}
            aria-pressed={isActive}
            className={cn(
              'h-auto min-h-[84px] flex-col items-start gap-2 rounded-2xl border px-3.5 py-3 text-left shadow-none transition-all duration-200',
              isActive
                ? 'border-[var(--workspace-border-strong)] bg-[linear-gradient(180deg,#eff6ff_0%,#ffffff_100%)] text-[var(--brand-600)] shadow-[0_10px_24px_rgba(37,99,235,0.10)]'
                : 'border-[var(--workspace-border)] bg-white text-[var(--text-primary)] hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)]',
            )}
            data-state={isActive ? 'active' : 'inactive'}
            size="md"
            variant="outline"
            onClick={() => onToolSelect(tool.key)}
          >
            <div
              className={cn(
                'flex h-9 w-9 items-center justify-center rounded-xl border',
                isActive
                  ? 'border-[var(--brand-100)] bg-[var(--brand-100)] text-[var(--brand-600)]'
                  : 'border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] text-[var(--text-secondary)]',
              )}
            >
              <Icon className="h-4 w-4" />
            </div>
            <div className="space-y-0.5">
              <div className="text-sm font-semibold">{tool.label}</div>
              <div className="text-[11px] font-medium text-[var(--text-muted)]">{tool.helper}</div>
            </div>
          </Button>
        )
      })}
    </div>
  )
}
