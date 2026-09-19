import { API_BASE } from '@/lib/api/client'
import type { ImageSearchResult } from '@/lib/types'

export async function searchByImage(file: File, topK = 5): Promise<ImageSearchResult[]> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/image/search?top_k=${topK}`, {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    const fallback = `HTTP ${response.status}`
    const detail = await response
      .json()
      .then((body) => (body?.detail ? `${fallback}: ${body.detail}` : fallback))
      .catch(() => fallback)

    throw new Error(detail)
  }

  return (await response.json()) as ImageSearchResult[]
}
