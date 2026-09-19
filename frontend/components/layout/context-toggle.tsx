import { PanelRightClose, PanelRightOpen } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface ContextToggleProps {
  open: boolean
  onToggle: () => void
}

export function ContextToggle({ open, onToggle }: ContextToggleProps) {
  return (
    <Button
      aria-label={open ? '收起上下文' : '展开上下文'}
      className="h-10 rounded-xl border-[var(--workspace-border)] bg-white px-3.5 text-sm text-[var(--text-secondary)] shadow-none hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)]"
      onClick={onToggle}
      size="md"
      type="button"
      variant="outline"
    >
      {open ? <PanelRightClose className="h-4 w-4" /> : <PanelRightOpen className="h-4 w-4" />}
      {open ? '收起上下文' : '展开上下文'}
    </Button>
  )
}
