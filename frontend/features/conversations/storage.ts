import type { ConversationRecord } from '@/features/conversations/types'

const CONVERSATIONS_KEY = 'sib_rag_conversations'
const ACTIVE_CONVERSATION_KEY = 'sib_rag_active_conversation'
const MAX_CONVERSATIONS = 50

function hasBrowserStorage(): boolean {
  return typeof window !== 'undefined'
}

function readConversations(): ConversationRecord[] {
  if (!hasBrowserStorage()) return []

  try {
    const raw = localStorage.getItem(CONVERSATIONS_KEY)
    return raw ? (JSON.parse(raw) as ConversationRecord[]) : []
  } catch {
    return []
  }
}

function writeConversations(records: ConversationRecord[]): void {
  if (!hasBrowserStorage()) return

  try {
    localStorage.setItem(CONVERSATIONS_KEY, JSON.stringify(records))
  } catch {
    // 忽略存储写入失败（如容量限制）
  }
}

export function loadConversations(): ConversationRecord[] {
  return readConversations().sort((a, b) => b.updatedAt - a.updatedAt)
}

export function getConversation(id: string): ConversationRecord | undefined {
  return readConversations().find((record) => record.id === id)
}

export function saveConversation(record: ConversationRecord): void {
  const records = readConversations()
  const index = records.findIndex((item) => item.id === record.id)

  if (index >= 0) {
    records[index] = record
  } else {
    records.unshift(record)
  }

  writeConversations(records.slice(0, MAX_CONVERSATIONS))
}

export function deleteConversation(id: string): void {
  const records = readConversations().filter((record) => record.id !== id)
  writeConversations(records)

  if (getActiveConversationId() === id) {
    setActiveConversationId(null)
  }
}

export function clearConversations(): void {
  writeConversations([])
  setActiveConversationId(null)
}

export function getActiveConversationId(): string | null {
  if (!hasBrowserStorage()) return null

  try {
    return localStorage.getItem(ACTIVE_CONVERSATION_KEY)
  } catch {
    return null
  }
}

export function setActiveConversationId(id: string | null): void {
  if (!hasBrowserStorage()) return

  try {
    if (id) {
      localStorage.setItem(ACTIVE_CONVERSATION_KEY, id)
    } else {
      localStorage.removeItem(ACTIVE_CONVERSATION_KEY)
    }
  } catch {
    // 忽略存储写入失败（如容量限制/隐私模式限制）
  }
}

export function createConversation(firstQuery?: string): ConversationRecord {
  const now = Date.now()

  return {
    id: crypto.randomUUID(),
    title: firstQuery?.slice(0, 40) || '新对话',
    messages: [],
    createdAt: now,
    updatedAt: now,
  }
}
