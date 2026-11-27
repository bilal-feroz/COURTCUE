// Backend location. Order: explicit build-time URL, a URL saved from the phone
// settings screen, then "same host as this page, port 8787" (simulator, QR
// sideload on a LAN, or the backend serving this app under /app/).

const STORAGE_KEY = 'courtcue.api'

export function apiBase(): string {
  const fromEnv = (import.meta.env.VITE_COURTCUE_API as string | undefined)?.trim()
  if (fromEnv) return fromEnv.replace(/\/$/, '')
  const saved = safeGet(STORAGE_KEY)
  if (saved) return saved
  const { protocol, hostname, port } = window.location
  if (port === '8787') return `${protocol}//${hostname}:8787`
  const host = hostname || 'localhost'
  const proto = protocol === 'https:' ? 'https:' : 'http:'
  return `${proto}//${host}:8787`
}

export function setApiBase(url: string): void {
  const clean = url.trim().replace(/\/$/, '')
  if (clean) localStorage.setItem(STORAGE_KEY, clean)
  else localStorage.removeItem(STORAGE_KEY)
}

export function wsBase(): string {
  return apiBase().replace(/^http/, 'ws')
}

function safeGet(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
