import { beforeEach, describe, expect, it, vi } from 'vitest'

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

describe('user storage', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    vi.resetModules()
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      value: createLocalStorageMock(),
    })
  })

  it('creates and persists a stable user id once per browser', async () => {
    const randomUUID = vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('user-1')
    const { getStableUserId } = await import('@/features/user/storage')

    expect(getStableUserId()).toBe('user-1')
    expect(getStableUserId()).toBe('user-1')
    expect(localStorage.getItem('sib_rag_user_id')).toBe('user-1')
    expect(randomUUID).toHaveBeenCalledTimes(1)
  })

  it('falls back to an in-memory id when localStorage throws', async () => {
    vi.resetModules()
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
        clear() {},
        key() {
          return null
        },
        length: 0,
      } as Storage,
    })

    const randomUUID = vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('fallback-user')
    const { getStableUserId } = await import('@/features/user/storage')

    expect(getStableUserId()).toBe('fallback-user')
    expect(getStableUserId()).toBe('fallback-user')
    expect(randomUUID).toHaveBeenCalledTimes(1)
  })

  it('falls back and reuses in-memory id when read succeeds but write fails', async () => {
    vi.resetModules()
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      value: {
        getItem() {
          return null
        },
        setItem() {
          throw new Error('write failed')
        },
        removeItem() {},
        clear() {},
        key() {
          return null
        },
        length: 0,
      } as Storage,
    })

    const randomUUID = vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('write-fallback')
    const { getStableUserId } = await import('@/features/user/storage')

    expect(getStableUserId()).toBe('write-fallback')
    expect(getStableUserId()).toBe('write-fallback')
    expect(randomUUID).toHaveBeenCalledTimes(1)
  })

  it('reads persisted id from localStorage after module reload', async () => {
    const firstRandom = vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('persisted-user')
    const firstModule = await import('@/features/user/storage')
    expect(firstModule.getStableUserId()).toBe('persisted-user')
    expect(firstRandom).toHaveBeenCalledTimes(1)

    vi.restoreAllMocks()
    vi.resetModules()

    const secondRandom = vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('new-user')
    const secondModule = await import('@/features/user/storage')
    expect(secondModule.getStableUserId()).toBe('persisted-user')
    expect(secondRandom).toHaveBeenCalledTimes(0)
  })

  it('returns ephemeral ids in non-browser environments', async () => {
    vi.resetModules()
    vi.stubGlobal('window', undefined)
    vi.stubGlobal('localStorage', undefined)

    const randomUUID = vi
      .spyOn(globalThis.crypto, 'randomUUID')
      .mockReturnValueOnce('server-user-1')
      .mockReturnValueOnce('server-user-2')
    const { getStableUserId } = await import('@/features/user/storage')

    expect(getStableUserId()).toBe('server-user-1')
    expect(getStableUserId()).toBe('server-user-2')
    expect(randomUUID).toHaveBeenCalledTimes(2)
  })
})
