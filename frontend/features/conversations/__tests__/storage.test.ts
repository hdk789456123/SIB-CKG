import { beforeEach, describe, expect, it } from 'vitest'

import {
  deleteConversation,
  getActiveConversationId,
  loadConversations,
  saveConversation,
  setActiveConversationId,
} from '@/features/conversations/storage'
import type { ConversationRecord } from '@/features/conversations/types'

function createLocalStorageMock(): Storage {
  let store: Record<string, string> = {}
  return {
    get length() {
      return Object.keys(store).length
    },
    clear() {
      store = {}
    },
    getItem(key: string) {
      return key in store ? store[key] : null
    },
    key(index: number) {
      return Object.keys(store)[index] ?? null
    },
    removeItem(key: string) {
      delete store[key]
    },
    setItem(key: string, value: string) {
      store[key] = value
    },
  }
}

function buildConversation(partial: Partial<ConversationRecord> & Pick<ConversationRecord, 'id'>): ConversationRecord {
  const now = Date.now()
  return {
    id: partial.id,
    title: partial.title ?? '对话',
    messages: partial.messages ?? [],
    createdAt: partial.createdAt ?? now,
    updatedAt: partial.updatedAt ?? now,
  }
}

describe('conversation storage', () => {
  beforeEach(() => {
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      value: createLocalStorageMock(),
    })
  })

  it('persists saved conversations and returns them sorted by updatedAt desc', () => {
    const older = buildConversation({ id: 'conv-1', updatedAt: 1000, createdAt: 1000, title: 'older' })
    const newer = buildConversation({ id: 'conv-2', updatedAt: 2000, createdAt: 2000, title: 'newer' })

    saveConversation(older)
    saveConversation(newer)

    const records = loadConversations()

    expect(records).toHaveLength(2)
    expect(records.map((item) => item.id)).toEqual(['conv-2', 'conv-1'])
    expect(records[0].title).toBe('newer')
    expect(records[1].title).toBe('older')
  })

  it('deletes a conversation by id', () => {
    saveConversation(buildConversation({ id: 'conv-1', updatedAt: 1000 }))
    saveConversation(buildConversation({ id: 'conv-2', updatedAt: 2000 }))

    deleteConversation('conv-2')

    const records = loadConversations()
    expect(records).toHaveLength(1)
    expect(records[0].id).toBe('conv-1')
  })

  it('returns empty list when conversation payload is malformed json', () => {
    localStorage.setItem('sib_rag_conversations', '{bad-json')

    const records = loadConversations()

    expect(records).toEqual([])
  })

  it('persists active conversation id and clears it when active conversation is deleted', () => {
    saveConversation(buildConversation({ id: 'conv-1', updatedAt: 1000 }))
    saveConversation(buildConversation({ id: 'conv-2', updatedAt: 2000 }))

    setActiveConversationId('conv-2')
    expect(getActiveConversationId()).toBe('conv-2')

    deleteConversation('conv-2')
    expect(getActiveConversationId()).toBeNull()
  })

  it('fails soft when active conversation storage operations throw', () => {
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      value: {
        getItem() {
          throw new Error('read failed')
        },
        setItem() {
          throw new Error('write failed')
        },
        removeItem() {
          throw new Error('remove failed')
        },
      } as Partial<Storage>,
    })

    expect(() => getActiveConversationId()).not.toThrow()
    expect(getActiveConversationId()).toBeNull()
    expect(() => setActiveConversationId('conv-1')).not.toThrow()
    expect(() => setActiveConversationId(null)).not.toThrow()
  })
})
