const USER_ID_KEY = 'sib_rag_user_id'

let fallbackUserId: string | null = null

function isBrowserEnvironment(): boolean {
  return typeof window !== 'undefined'
}

function createUserId(): string {
  return crypto.randomUUID()
}

export function getStableUserId(): string {
  // Stability is only guaranteed in browser runtimes.
  // In SSR/Node/pre-render paths, avoid process-global IDs that can leak across requests.
  if (!isBrowserEnvironment()) {
    return createUserId()
  }

  try {
    const existing = localStorage.getItem(USER_ID_KEY)
    if (existing) return existing

    const created = fallbackUserId ?? createUserId()
    try {
      localStorage.setItem(USER_ID_KEY, created)
      return created
    } catch {
      fallbackUserId ??= created
      return fallbackUserId
    }
  } catch {
    fallbackUserId ??= createUserId()
    return fallbackUserId
  }
}
