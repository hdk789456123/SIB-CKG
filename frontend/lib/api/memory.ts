import { requestJson } from '@/lib/api/client'
import type {
  MemoryItem,
  MemoryListResponse,
  MemorySessionStatus,
  SaveMemoryPayload,
} from '@/lib/types'

export function fetchMemories(userId: string, limit = 20): Promise<MemoryListResponse> {
  const params = new URLSearchParams({ user_id: userId, limit: String(limit) })
  return requestJson<MemoryListResponse>(`/memory?${params.toString()}`, { cache: 'no-store' })
}

export function saveMemory(payload: SaveMemoryPayload): Promise<{ ok: boolean; message: string }> {
  return requestJson('/memory', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteMemory(memoryId: number, userId: string): Promise<{ ok: boolean; deleted_id: number }> {
  const params = new URLSearchParams({ user_id: userId })
  return requestJson(`/memory/${memoryId}?${params.toString()}`, { method: 'DELETE' })
}

export function clearMemories(userId: string): Promise<{ ok: boolean; deleted_count: number }> {
  const params = new URLSearchParams({ user_id: userId })
  return requestJson(`/memory?${params.toString()}`, { method: 'DELETE' })
}

export function fetchMemorySessionStatus(): Promise<MemorySessionStatus> {
  return requestJson('/memory/session/status', { cache: 'no-store' })
}

export type { MemoryItem }
