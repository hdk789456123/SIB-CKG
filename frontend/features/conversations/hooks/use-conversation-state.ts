import { useCallback, useEffect, useMemo, useState } from 'react'

import type { ConversationRecord } from '@/features/conversations/types'
import {
  createConversation,
  deleteConversation,
  getActiveConversationId,
  loadConversations,
  saveConversation,
  setActiveConversationId,
} from '@/features/conversations/storage'

interface UseConversationStateResult {
  records: ConversationRecord[]
  activeId: string | null
  activeRecord: ConversationRecord | null
  create: (firstQuery?: string) => ConversationRecord
  remove: (id: string) => void
  select: (id: string | null) => void
  refresh: () => ConversationRecord[]
}

export function useConversationState(): UseConversationStateResult {
  const [records, setRecords] = useState<ConversationRecord[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)

  const refresh = useCallback(() => {
    const latest = loadConversations()
    const persistedActiveId = getActiveConversationId()
    const hasPersistedActive = persistedActiveId
      ? latest.some((record) => record.id === persistedActiveId)
      : false

    const nextActiveId = hasPersistedActive ? persistedActiveId : latest[0]?.id ?? null

    setRecords(latest)
    setActiveId(nextActiveId)
    setActiveConversationId(nextActiveId)

    return latest
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const select = useCallback((id: string | null) => {
    setActiveId(id)
    setActiveConversationId(id)
  }, [])

  const create = useCallback((firstQuery?: string) => {
    const record = createConversation(firstQuery)
    saveConversation(record)

    const latest = loadConversations()
    setRecords(latest)
    setActiveId(record.id)
    setActiveConversationId(record.id)

    return record
  }, [])

  const remove = useCallback((id: string) => {
    const wasActive = activeId === id
    deleteConversation(id)

    const latest = loadConversations()
    setRecords(latest)

    if (wasActive) {
      const nextActiveId = latest[0]?.id ?? null
      setActiveId(nextActiveId)
      setActiveConversationId(nextActiveId)
      return
    }

    if (activeId && !latest.some((record) => record.id === activeId)) {
      setActiveId(null)
      setActiveConversationId(null)
    }
  }, [activeId])

  const activeRecord = useMemo(() => {
    if (!activeId) return null
    return records.find((record) => record.id === activeId) ?? null
  }, [records, activeId])

  return {
    records,
    activeId,
    activeRecord,
    create,
    remove,
    select,
    refresh,
  }
}
