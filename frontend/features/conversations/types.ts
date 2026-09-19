import type { AgentResponse } from '@/lib/types'

export type ConversationRole = 'user' | 'assistant'

export interface ChatMessageRecord {
  id: string
  role: ConversationRole
  content: string
  mode?: string
  response?: AgentResponse
  timestamp: number
}

export interface ConversationRecord {
  id: string
  title: string
  messages: ChatMessageRecord[]
  createdAt: number
  updatedAt: number
}
