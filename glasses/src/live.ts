// WebSocket to the backend's live session.
//
// * Reconnects with backoff (0.5 s → 8 s); the server pushes full state on
//   every reconnect, so the lens is never left blank or stale.
// * Audio frames are queued while (re)connecting, capped at ~3 s so a long
//   outage can't build an unbounded backlog of someone's speech.
// * A ping every 5 s detects half-open sockets the browser hasn't noticed.

import { wsBase } from './config'
import type { Intent, Mode, ServerMsg } from './types'

const MAX_QUEUED_FRAMES = 30 // 30 × 100 ms
export type Connection = 'connecting' | 'open' | 'offline' | 'closed'

export class LiveClient {
  private ws: WebSocket | null = null
  private backoff = 500
  private retry: number | null = null
  private pinger: number | null = null
  private lastPong = 0
  private queue: Uint8Array<ArrayBuffer>[] = []
  private closedByUs = false
  connection: Connection = 'connecting'

  constructor(
    readonly sessionId: number,
    private onMessage: (msg: ServerMsg) => void,
    private onConnection: (c: Connection) => void,
  ) {}

  connect(): void {
    this.closedByUs = false
    this.setConn('connecting')
    let ws: WebSocket
    try {
      ws = new WebSocket(`${wsBase()}/ws/live/${this.sessionId}`)
    } catch {
      this.scheduleReconnect()
      return
    }
    ws.binaryType = 'arraybuffer'
    this.ws = ws
    ws.onopen = () => {
      this.backoff = 500
      this.lastPong = Date.now()
      this.setConn('open')
      for (const f of this.queue.splice(0)) ws.send(f)
      this.startPing()
    }
    ws.onmessage = ev => {
      if (typeof ev.data !== 'string') return
      let msg: ServerMsg
      try {
        msg = JSON.parse(ev.data)
      } catch {
        return
      }
      if (msg.type === 'pong') this.lastPong = Date.now()
      if (msg.type === 'error' && msg.fatal) this.closedByUs = true
      this.onMessage(msg)
    }
    ws.onclose = () => {
      this.stopPing()
      this.ws = null
      if (this.closedByUs) {
        this.setConn('closed')
        return
      }
      this.setConn('offline')
      this.scheduleReconnect()
    }
    ws.onerror = () => ws.close()
  }

  private setConn(c: Connection) {
    if (this.connection === c) return
    this.connection = c
    this.onConnection(c)
  }

  private scheduleReconnect() {
    if (this.retry !== null) return
    this.retry = window.setTimeout(() => {
      this.retry = null
      this.connect()
    }, this.backoff)
    this.backoff = Math.min(this.backoff * 2, 8000)
  }

  private startPing() {
    this.stopPing()
    this.pinger = window.setInterval(() => {
      if (Date.now() - this.lastPong > 12000) {
        this.ws?.close() // half-open: force a reconnect
        return
      }
      this.send({ type: 'ping', t: Date.now() })
    }, 5000)
  }

  private stopPing() {
    if (this.pinger !== null) clearInterval(this.pinger)
    this.pinger = null
  }

  send(msg: Record<string, unknown>): boolean {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(msg))
      return true
    }
    return false
  }

  /** PCM frame with a leading speaker-role byte (0 unknown, 1 self, 2 other). */
  sendAudio(frame: Uint8Array<ArrayBuffer>): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(frame)
      return
    }
    this.queue.push(frame)
    if (this.queue.length > MAX_QUEUED_FRAMES) this.queue.splice(0, this.queue.length - MAX_QUEUED_FRAMES)
  }

  dropQueuedAudio(): void {
    this.queue = []
  }

  start(mode: Mode) { return this.send({ type: 'start', mode }) }
  pause(via = 'touch') { this.dropQueuedAudio(); return this.send({ type: 'pause', via }) }
  resume(via = 'touch') { return this.send({ type: 'resume', via }) }
  end() { this.dropQueuedAudio(); return this.send({ type: 'end' }) }
  command(intent: Intent, cueId: number | null, via = 'touch') {
    return this.send({ type: 'command', intent, cue_id: cueId, via })
  }
  micState(on: boolean, source = 'glasses') { return this.send({ type: 'mic_state', on, source }) }
  typed(text: string, role = 'other') { return this.send({ type: 'typed', text, role }) }

  close(): void {
    this.closedByUs = true
    if (this.retry !== null) clearTimeout(this.retry)
    this.retry = null
    this.stopPing()
    this.ws?.close()
    this.ws = null
  }
}
