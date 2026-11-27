// REST client. Every call has a timeout: a hung request must never leave the
// UI spinning forever.

import { apiBase } from './config'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export async function api<T = unknown>(path: string, init: RequestInit = {}, timeoutMs = 8000): Promise<T> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeoutMs)
  try {
    const res = await fetch(apiBase() + path, {
      ...init,
      signal: ctrl.signal,
      headers: init.body ? { 'Content-Type': 'application/json', ...(init.headers ?? {}) } : init.headers,
    })
    if (res.status === 204) return undefined as T
    const text = await res.text()
    const body = text ? safeJson(text) : undefined
    if (!res.ok) {
      const detail = (body as { detail?: unknown } | undefined)?.detail
      throw new ApiError(typeof detail === 'string' ? detail : `HTTP ${res.status}`, res.status)
    }
    return (body ?? text) as T
  } catch (e) {
    if (e instanceof ApiError) throw e
    if ((e as Error).name === 'AbortError') throw new ApiError('The COURTCUE server did not answer in time.', 0)
    throw new ApiError(`Cannot reach the COURTCUE server at ${apiBase()}.`, 0)
  } finally {
    clearTimeout(timer)
  }
}

export const get = <T>(p: string) => api<T>(p)
export const post = <T>(p: string, body?: unknown, timeoutMs?: number) =>
  api<T>(p, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }, timeoutMs)
export const patch = <T>(p: string, body: unknown) => api<T>(p, { method: 'PATCH', body: JSON.stringify(body) })
export const del = (p: string) => api<void>(p, { method: 'DELETE' })

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}
