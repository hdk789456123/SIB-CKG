'use client'

import { useState } from 'react'
import {
  Beaker, Plus, MessageSquare, Trash2, Network, ImageIcon,
  Brain, BarChart3, Download, ChevronLeft, Settings, Zap,
  X, User,
} from 'lucide-react'
import type { ConversationRecord } from '@/features/conversations/types'

interface Props {
  conversations: ConversationRecord[]
  activeId: string | null
  onSelect: (id: string) => void
  onNewChat: () => void
  onDelete: (id: string) => void
  onClearAll: () => void
  userId: string
  userIdInput: string
  onUserIdInputChange: (v: string) => void
  onUserIdConfirm: () => void
  onUserIdClear: () => void
  memoryEnabled: boolean
  onOpenGraph: () => void
  onOpenImageSearch: () => void
  onOpenMemory: () => void
  onOpenEval: () => void
  collapsed: boolean
  onToggle: () => void
}

export function Sidebar({
  conversations, activeId, onSelect, onNewChat, onDelete, onClearAll,
  userId, userIdInput, onUserIdInputChange, onUserIdConfirm, onUserIdClear,
  memoryEnabled,
  onOpenGraph, onOpenImageSearch, onOpenMemory, onOpenEval,
  collapsed, onToggle,
}: Props) {
  const [showSettings, setShowSettings] = useState(false)

  return (
    <>
      <aside className={`
        ${collapsed ? 'w-0' : 'w-[280px]'}
        flex-shrink-0 bg-bg-elevated border-r border-line overflow-hidden
        transition-all duration-300 ease-in-out flex flex-col h-screen
      `}>
        <div className="flex flex-col h-full w-[280px] min-w-[280px]">
          {/* Header */}
          <div className="px-4 pt-5 pb-3 border-b border-line-soft">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-accent/25 to-blue/15 border border-accent/20 flex items-center justify-center">
                  <Beaker className="w-4 h-4 text-accent" />
                </div>
                <div>
                  <h1 className="text-sm font-bold text-text leading-tight">SIB-CKG</h1>
                  <p className="text-[10px] text-muted">Research Workspace</p>
                </div>
              </div>
              <button
                onClick={onToggle}
                className="p-1.5 rounded-lg text-muted hover:text-text hover:bg-panel-soft transition"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            </div>

            <button
              onClick={onNewChat}
              className="w-full flex items-center gap-2 px-3 py-2.5 rounded-xl border border-line bg-panel hover:bg-panel-soft hover:border-accent/20 transition text-sm text-text-dim"
            >
              <Plus className="w-4 h-4 text-accent" />
              <span>新建对话</span>
            </button>
          </div>

          {/* Conversations */}
          <div className="flex-1 overflow-y-auto px-2 py-2">
            {conversations.length === 0 ? (
              <p className="text-xs text-muted/50 text-center py-8">暂无对话记录</p>
            ) : (
              <div className="space-y-0.5">
                {conversations.map(conv => (
                  <div
                    key={conv.id}
                    className={`group flex items-center gap-2 px-3 py-2.5 rounded-xl cursor-pointer transition ${
                      activeId === conv.id
                        ? 'bg-panel-soft border border-accent/15 text-text'
                        : 'hover:bg-panel-soft/60 text-text-dim border border-transparent'
                    }`}
                    onClick={() => onSelect(conv.id)}
                  >
                    <MessageSquare className="w-3.5 h-3.5 shrink-0 text-muted" />
                    <div className="flex-1 min-w-0">
                      <div className="text-xs truncate">{conv.title}</div>
                      <div className="text-[10px] text-muted/50 mt-0.5">
                        {conv.messages.length} 条 · {timeAgo(conv.updatedAt)}
                      </div>
                    </div>
                    <button
                      onClick={e => { e.stopPropagation(); onDelete(conv.id) }}
                      className="shrink-0 p-1 rounded text-muted/20 opacity-0 group-hover:opacity-100 hover:text-red transition"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Tools */}
          <div className="px-3 py-2 border-t border-line-soft">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-muted mb-1.5 px-1">工具</div>
            <div className="grid grid-cols-2 gap-1">
              {[
                { label: '知识图谱', icon: Network, onClick: onOpenGraph },
                { label: '以图搜图', icon: ImageIcon, onClick: onOpenImageSearch },
                { label: '长期记忆', icon: Brain, onClick: onOpenMemory, badge: memoryEnabled && !!userId },
                { label: 'RAGAS', icon: BarChart3, onClick: onOpenEval },
              ].map(item => (
                <button
                  key={item.label}
                  onClick={item.onClick}
                  className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-[11px] text-muted hover:text-text-dim hover:bg-panel-soft border border-transparent hover:border-line-soft transition"
                >
                  <item.icon className="w-3.5 h-3.5 shrink-0" />
                  {item.label}
                  {item.badge && <span className="w-1.5 h-1.5 rounded-full bg-green ml-auto shrink-0" />}
                </button>
              ))}
            </div>
          </div>

          {/* Export */}
          <div className="px-3 py-2 border-t border-line-soft">
            <div className="grid grid-cols-2 gap-1">
              <a href="/api/export/csv" target="_blank" rel="noreferrer"
                className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-[11px] text-muted hover:text-text-dim hover:bg-panel-soft transition">
                <Download className="w-3.5 h-3.5" /> CSV
              </a>
              <a href="/api/graph/export" target="_blank" rel="noreferrer"
                className="flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-[11px] text-muted hover:text-text-dim hover:bg-panel-soft transition">
                <Download className="w-3.5 h-3.5" /> GraphML
              </a>
            </div>
          </div>

          {/* User Settings */}
          <div className="px-3 py-3 border-t border-line-soft">
            <button
              onClick={() => setShowSettings(v => !v)}
              className="w-full flex items-center gap-2 px-2 py-2 rounded-lg text-xs text-muted hover:text-text-dim hover:bg-panel-soft transition"
            >
              {userId ? (
                <div className="w-6 h-6 rounded-full bg-accent-dim border border-accent-border flex items-center justify-center">
                  <User className="w-3 h-3 text-accent" />
                </div>
              ) : (
                <Settings className="w-4 h-4 shrink-0" />
              )}
              <span className="flex-1 text-left truncate">
                {userId ? `@${userId}` : '设置用户 ID'}
              </span>
              {memoryEnabled && userId && (
                <span className="flex items-center gap-1 text-[9px] text-green">
                  <Zap className="w-2.5 h-2.5" /> 记忆
                </span>
              )}
            </button>

            {showSettings && (
              <div className="mt-2 px-1 space-y-2 animate-[fade-in_0.2s_ease-out]">
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    value={userIdInput}
                    onChange={e => onUserIdInputChange(e.target.value)}
                    placeholder="输入用户名"
                    className="flex-1 min-w-0 text-xs px-2.5 py-1.5 rounded-lg border border-line bg-bg text-text placeholder:text-muted/40 outline-none focus:border-accent/40 transition"
                    onKeyDown={e => { if (e.key === 'Enter') onUserIdConfirm() }}
                  />
                  <button
                    onClick={onUserIdConfirm}
                    className="px-2.5 py-1.5 text-[11px] font-medium rounded-lg bg-accent/10 text-accent border border-accent/20 hover:bg-accent/20 transition"
                  >
                    确认
                  </button>
                </div>
                {userId && (
                  <button
                    onClick={onUserIdClear}
                    className="text-[10px] text-muted hover:text-red transition"
                  >
                    清除用户 ID
                  </button>
                )}
                {conversations.length > 0 && (
                  <button
                    onClick={onClearAll}
                    className="flex items-center gap-1 text-[10px] text-muted hover:text-red transition"
                  >
                    <Trash2 className="w-3 h-3" /> 清空所有对话
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Toggle button when collapsed */}
      {collapsed && (
        <button
          onClick={onToggle}
          className="fixed top-4 left-4 z-50 w-9 h-9 rounded-xl bg-panel border border-line flex items-center justify-center text-muted hover:text-accent hover:border-accent/30 transition shadow-lg"
        >
          <MessageSquare className="w-4 h-4" />
        </button>
      )}
    </>
  )
}

function timeAgo(timestamp: number): string {
  const diff = Date.now() - timestamp
  if (diff < 60_000) return '刚刚'
  if (diff < 3600_000) return `${Math.floor(diff / 60_000)}分钟前`
  if (diff < 86400_000) return `${Math.floor(diff / 3600_000)}小时前`
  if (diff < 604800_000) return `${Math.floor(diff / 86400_000)}天前`
  return new Date(timestamp).toLocaleDateString('zh-CN')
}
