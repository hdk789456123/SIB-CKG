'use client'

import { useState, useCallback } from 'react'
import { Brain, RefreshCw, Trash2, X, Loader2, Plus } from 'lucide-react'
import { Dialog } from '@/components/Dialog'
import { useMemoryStatusQuery } from '@/features/tools/memory/hooks/use-memory-status-query'
import { useMemoryQueries } from '@/features/tools/memory/hooks/use-memory-queries'

interface Props {
  open: boolean
  onClose: () => void
  userId: string
}

const TYPE_LABEL: Record<string, string> = { fact: '📌 事实', preference: '⚙️ 偏好', summary: '📋 摘要' }
const TYPE_COLOR: Record<string, string> = {
  fact: 'bg-[var(--brand-100)] text-[var(--brand-600)] border-[var(--brand-100)]',
  preference: 'bg-amber-50 text-amber-700 border-amber-100',
  summary: 'bg-emerald-50 text-emerald-700 border-emerald-100',
}

export function MemoryDialog({ open, onClose, userId }: Props) {
  const [newContent, setNewContent] = useState('')
  const [newType, setNewType] = useState('fact')
  const [newImportance, setNewImportance] = useState(1.0)
  const [showForm, setShowForm] = useState(false)
  const memoryStatusQuery = useMemoryStatusQuery({ enabled: open })
  const runtimeStatus = memoryStatusQuery.data
  const isCheckingRuntimeStatus = memoryStatusQuery.isLoading || memoryStatusQuery.isFetching
  const runtimeStatusError =
    memoryStatusQuery.error instanceof Error ? memoryStatusQuery.error.message : null
  const runtimeReady = Boolean(
    !isCheckingRuntimeStatus && runtimeStatus?.enabled && runtimeStatus?.checkpointer,
  )
  const runtimeUnavailable = Boolean(runtimeStatus && !isCheckingRuntimeStatus && !runtimeReady)
  const runtimeUnavailableMessage = runtimeUnavailable
    ? runtimeStatus?.message || '记忆后端未就绪，请检查服务配置后重试。'
    : null
  const runtimeInfoMessage =
    runtimeUnavailableMessage ??
    (!isCheckingRuntimeStatus && runtimeStatusError ? '无法确认记忆服务状态，请稍后重试。' : null)

  const {
    memories,
    isInitialLoading,
    isFetching,
    isSaving,
    isDeleting,
    isClearing,
    errorMessage,
    refresh,
    saveMemory,
    deleteMemory,
    clearMemories,
  } = useMemoryQueries({
    userId,
    memoryEnabled: runtimeReady,
    limit: 50,
    enabled: open,
  })
  const combinedErrorMessage =
    Array.from(new Set([runtimeStatusError, errorMessage].filter(Boolean))).join('；') || null

  const handleDelete = useCallback(
    async (id: number) => {
      try {
        await deleteMemory(id)
      } catch {
        // error state is handled in useMemoryQueries
      }
    },
    [deleteMemory],
  )

  const handleClearAll = useCallback(async () => {
    if (!confirm(`确定清空用户 "${userId}" 的全部长期记忆？`)) return

    try {
      await clearMemories()
    } catch {
      // error state is handled in useMemoryQueries
    }
  }, [clearMemories, userId])

  const handleSave = useCallback(async () => {
    if (!newContent.trim()) return

    try {
      await saveMemory({
        content: newContent.trim(),
        memory_type: newType,
        importance: newImportance,
      })

      setNewContent('')
      setNewImportance(1.0)
    } catch {
      // error state is handled in useMemoryQueries
    }
  }, [newContent, newType, newImportance, saveMemory])

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="长期记忆"
      subtitle={
        isCheckingRuntimeStatus
          ? '正在检查记忆服务状态…'
          : runtimeUnavailable
            ? '记忆后端未就绪'
            : runtimeStatusError
              ? '记忆状态暂不可用'
              : !userId
                ? '当前用户标识尚未就绪，暂时无法加载长期记忆。'
                : `@${userId} · ${memories.length} 条记忆`
      }
      icon={<Brain className="h-5 w-5 text-[var(--brand-600)]" />}
    >
      {combinedErrorMessage && (
        <div className="mb-4 flex items-center gap-2 rounded-2xl border border-[var(--danger-500)]/20 bg-[var(--danger-500)]/5 p-3 text-xs text-[var(--danger-500)]">
          <X className="h-3.5 w-3.5 shrink-0" /> {combinedErrorMessage}
        </div>
      )}

      {isCheckingRuntimeStatus ? (
        <div className="py-6 text-center text-sm text-[var(--text-muted)]">正在检查记忆服务状态…</div>
      ) : runtimeInfoMessage ? (
        <p className="text-sm text-[var(--text-muted)]">{runtimeInfoMessage}</p>
      ) : !userId ? (
        <p className="text-sm text-[var(--text-muted)]">当前用户标识尚未就绪，暂时无法加载长期记忆。</p>
      ) : (
        <div className="space-y-4">
          <div className="flex gap-2">
            <button onClick={() => void refresh()} disabled={isFetching}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--workspace-border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] transition hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)] disabled:opacity-40">
              {isFetching ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
              刷新
            </button>
            {memories.length > 0 && (
              <button onClick={() => void handleClearAll()} disabled={isClearing}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--danger-500)]/20 bg-white px-3 py-1.5 text-xs font-medium text-[var(--danger-500)] transition hover:bg-[var(--danger-500)]/5 disabled:opacity-40">
                <Trash2 className="h-3 w-3" /> {isClearing ? '清空中…' : '清空全部'}
              </button>
            )}
          </div>

          <div className="max-h-[350px] overflow-y-auto space-y-0">
            {isInitialLoading && memories.length === 0 && <div className="py-6 text-center text-sm text-[var(--text-muted)]">加载中…</div>}
            {!isInitialLoading && memories.length === 0 && <div className="py-6 text-center text-sm text-[var(--text-muted)]">暂无长期记忆</div>}
            {memories.map((m, idx) => (
              <div key={m.id ?? idx} className={`flex items-start gap-2 py-2.5 ${idx < memories.length - 1 ? 'border-b border-[var(--workspace-border)]' : ''}`}>
                <span className={`shrink-0 text-[10px] font-bold px-1.5 py-0.5 rounded border mt-0.5 ${TYPE_COLOR[m.memory_type] ?? 'bg-panel-soft text-muted border-line'}`}>
                  {TYPE_LABEL[m.memory_type] ?? m.memory_type}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="text-xs leading-relaxed text-[var(--text-secondary)]">{m.content}</div>
                  {m.source_query && (
                    <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">来源：{m.source_query.slice(0, 60)}{m.source_query.length > 60 ? '…' : ''}</div>
                  )}
                  <div className="mt-0.5 text-[10px] text-[var(--text-muted)]/70">
                    重要性 {m.importance.toFixed(1)}{m.created_at ? `  ·  ${m.created_at.slice(0, 10)}` : ''}
                  </div>
                </div>
                <button onClick={() => m.id != null && void handleDelete(m.id)} disabled={isDeleting}
                  className="shrink-0 p-1 text-[var(--text-muted)]/50 transition hover:text-[var(--danger-500)] disabled:opacity-40">
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>

          <div>
            <button onClick={() => setShowForm(v => !v)} className="flex items-center gap-1.5 text-xs text-[var(--text-muted)] transition hover:text-[var(--brand-600)]">
              <Plus className="h-3 w-3" /> {showForm ? '收起' : '手动写入记忆'}
            </button>
            {showForm && (
              <div className="mt-3 space-y-2 animate-[fade-in_0.2s_ease-out]">
                <textarea value={newContent} onChange={e => setNewContent(e.target.value)}
                  placeholder="记忆内容…" rows={3}
                  className="w-full resize-y rounded-2xl border border-[var(--workspace-border)] bg-white px-3 py-2 text-sm text-[var(--text-primary)] outline-none transition placeholder:text-[var(--text-muted)]/60 focus:border-[var(--workspace-border-strong)]" />
                <div className="flex gap-2 items-center flex-wrap">
                  <select value={newType} onChange={e => setNewType(e.target.value)}
                    className="rounded-xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]">
                    <option value="fact">📌 事实</option>
                    <option value="preference">⚙️ 偏好</option>
                    <option value="summary">📋 摘要</option>
                  </select>
                  <label className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
                    重要性
                    <input type="number" min={0} max={10} step={0.5} value={newImportance}
                      onChange={e => setNewImportance(parseFloat(e.target.value) || 1)}
                      className="w-14 rounded-xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2 py-1 text-xs text-[var(--text-primary)]" />
                  </label>
                  <button onClick={() => void handleSave()} disabled={isSaving || !newContent.trim()}
                    className="rounded-xl border border-[var(--brand-100)] bg-[var(--brand-100)] px-3 py-1.5 text-xs font-medium text-[var(--brand-600)] transition hover:bg-[var(--brand-100)]/80 disabled:opacity-40">
                    {isSaving ? '保存中…' : '保存'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </Dialog>
  )
}
