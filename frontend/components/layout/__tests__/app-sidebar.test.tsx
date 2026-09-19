import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { AppSidebar } from '@/components/layout/app-sidebar'
import type { ConversationRecord } from '@/features/conversations/types'

function buildConversation(partial: Partial<ConversationRecord> & Pick<ConversationRecord, 'id'>): ConversationRecord {
  const now = Date.now()

  return {
    id: partial.id,
    title: partial.title ?? '未命名对话',
    messages: partial.messages ?? [],
    createdAt: partial.createdAt ?? now,
    updatedAt: partial.updatedAt ?? now,
  }
}

describe('AppSidebar', () => {
  it('renders sidebar as polished workspace navigation', () => {
    render(
      <AppSidebar
        conversations={[buildConversation({ id: 'conv-1', title: 'NASICON 路线' })]}
        activeConversationId="conv-1"
        activeToolKey={null}
        onConversationSelect={vi.fn()}
        onNewConversation={vi.fn()}
        onToolSelect={vi.fn()}
      />,
    )

    expect(screen.getByText('SIB-CKG')).toBeInTheDocument()
    expect(screen.getByText('钠离子电池正极材料知识图谱增强研究平台')).toBeInTheDocument()
    expect(screen.getByText('最近会话')).toBeInTheDocument()
    expect(screen.getByText('分析工具')).toBeInTheDocument()
  })

  it('renders conversation titles and supports selecting/new conversation actions', () => {
    const conversations = [
      buildConversation({ id: 'conv-1', title: '钠离子电池路线梳理' }),
      buildConversation({ id: 'conv-2', title: '层状氧化物实验设计' }),
    ]
    const handleSelectConversation = vi.fn()
    const handleNewConversation = vi.fn()

    render(
      <AppSidebar
        conversations={conversations}
        activeConversationId="conv-1"
        onConversationSelect={handleSelectConversation}
        onNewConversation={handleNewConversation}
        onToolSelect={vi.fn()}
      />,
    )

    const activeConversationButton = screen.getByRole('button', { name: '钠离子电池路线梳理' })
    const inactiveConversationButton = screen.getByRole('button', { name: '层状氧化物实验设计' })

    expect(activeConversationButton).toHaveAttribute('aria-current', 'page')
    expect(activeConversationButton).toHaveAttribute('data-state', 'active')
    expect(inactiveConversationButton).toHaveAttribute('data-state', 'inactive')

    fireEvent.click(inactiveConversationButton)
    fireEvent.click(screen.getByRole('button', { name: '新建对话' }))

    expect(handleSelectConversation).toHaveBeenCalledWith('conv-2')
    expect(handleNewConversation).toHaveBeenCalledTimes(1)
  })

  it('renders tool entries and exposes semantic selected state', () => {
    const handleToolSelect = vi.fn()

    render(
      <AppSidebar
        conversations={[]}
        activeConversationId={null}
        activeToolKey="memory"
        onConversationSelect={vi.fn()}
        onNewConversation={vi.fn()}
        onToolSelect={handleToolSelect}
      />,
    )

    const graphTool = screen.getByRole('button', { name: '知识图谱' })
    const imageSearchTool = screen.getByRole('button', { name: '以图搜图' })
    const memoryTool = screen.getByRole('button', { name: '长期记忆' })

    expect(memoryTool).toHaveAttribute('aria-pressed', 'true')
    expect(memoryTool).toHaveAttribute('data-state', 'active')
    expect(graphTool).toHaveAttribute('data-state', 'inactive')

    fireEvent.click(graphTool)
    fireEvent.click(imageSearchTool)

    expect(screen.getByRole('button', { name: 'RAGAS 评估' })).toBeInTheDocument()
    expect(handleToolSelect).toHaveBeenNthCalledWith(1, 'graph')
    expect(handleToolSelect).toHaveBeenNthCalledWith(2, 'image-search')
  })
})
