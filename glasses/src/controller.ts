// Orchestrates one session: server messages → state → lens, and glasses
// gestures / phone buttons → commands.
//
// Lens policy (attention first):
// * one card at a time; a new card waits until the current one has been up
//   for at least MIN_DWELL_MS so nothing flashes past unread;
// * while the interpreter is browsing history or reading a detail view, new
//   cards never steal the screen; a "+N" badge appears instead;
// * pausing turns the microphone off on the glasses, not just on the server.

import type { EvenAppBridge } from '@evenrealities/even_hub_sdk'
import { apiBase } from './config'
import { G2Lens } from './lens/g2'
import { InputNormaliser, type Gesture } from './glasses/input'
import { GlassesMic } from './glasses/mic'
import { LiveClient } from './live'
import { actionItems, buildLens, currentCue, DETAIL_ORDER, MENU, statusLeft, type ActionId, type LensPage } from './lens/model'
import type { Store } from './state'
import type { Cue, Intent, Mode, ServerMsg } from './types'

const MIN_DWELL_MS = 2500
const DETAIL_TIMEOUT_MS = 20000
const BROWSE_TIMEOUT_MS = 15000
const SESSION_KEY = 'courtcue.session'

export class Controller {
  client: LiveClient | null = null
  lens: G2Lens | null = null
  mic: GlassesMic | null = null
  private input: InputNormaliser
  private queue: Cue[] = []
  private lastShownAt = 0
  private dwellTimer: number | null = null
  private detailTimer: number | null = null
  private browseTimer: number | null = null
  private lastStatusText = ''
  private pageListeners = new Set<(p: LensPage) => void>()
  actionIndexHint = 0

  constructor(readonly store: Store, readonly bridge: EvenAppBridge | null) {
    this.input = new InputNormaliser(g => this.onGesture(g))
    if (bridge) {
      this.lens = new G2Lens(bridge)
      this.lens.onError = msg => this.store.update({ statusMessage: `Glasses: ${msg}` })
      this.mic = new GlassesMic(bridge, (frame: Uint8Array<ArrayBuffer>) => {
        this.client?.sendAudio(frame)
        this.store.state.lastAudioAt = Date.now()
      })
      bridge.onEvenHubEvent(event => {
        if (event.audioEvent) this.mic?.handle(event.audioEvent)
        else this.input.handle(event)
      })
    }
    store.subscribe(() => this.render())
    // Keep the listening indicator honest even when no messages arrive.
    window.setInterval(() => {
      const text = statusLeft(this.store.state)
      const toastExpired = this.store.state.toast && this.store.state.toast.until < Date.now()
      if (text !== this.lastStatusText || toastExpired) {
        if (toastExpired) this.store.state.toast = null
        this.store.update({})
      }
    }, 700)
    document.addEventListener('visibilitychange', () => this.onVisible())
  }

  onPage(l: (p: LensPage) => void): () => void {
    this.pageListeners.add(l)
    return () => this.pageListeners.delete(l)
  }

  render(): void {
    const page = buildLens(this.store.state)
    this.lastStatusText = statusLeft(this.store.state)
    this.lens?.render(page)
    for (const l of this.pageListeners) l(page)
  }

  // --- session ------------------------------------------------------------

  openSession(id: number): void {
    if (this.client?.sessionId === id) return
    this.closeSession(false)
    this.store.update({ cues: [], shownId: null, browseIndex: null, newSince: 0, view: 'live', summary: null, statusMessage: '', apiUrl: apiBase() })
    this.client = new LiveClient(id, m => this.onMessage(m), c => this.store.update({ conn: c }))
    this.client.connect()
    remember(SESSION_KEY, String(id), this.bridge)
  }

  closeSession(forget = true): void {
    void this.mic?.stop()
    this.client?.close()
    this.client = null
    this.queue = []
    this.store.update({ session: null, conn: 'none', cues: [], shownId: null, browseIndex: null, view: 'live', micOn: false })
    if (forget) remember(SESSION_KEY, '', this.bridge)
  }

  static async restoreSessionId(bridge: EvenAppBridge | null): Promise<number | null> {
    let raw = ''
    try {
      raw = (bridge ? await bridge.getLocalStorage(SESSION_KEY) : '') || localStorage.getItem(SESSION_KEY) || ''
    } catch {
      raw = localStorage.getItem(SESSION_KEY) || ''
    }
    const id = Number(raw)
    return Number.isFinite(id) && id > 0 ? id : null
  }

  async start(mode: Mode): Promise<void> {
    if (!this.client) return
    if (mode === 'live_mic') {
      const ok = await this.ensureMic()
      if (!ok) return
    }
    this.client.start(mode)
  }

  /** Start once the socket is open and the server reports the session ready. */
  async startWhenReady(mode: Mode, timeoutMs = 10000): Promise<boolean> {
    const until = Date.now() + timeoutMs
    while (Date.now() < until) {
      const s = this.store.state
      if (s.conn === 'open' && s.session?.status === 'ready') {
        await this.start(mode)
        return true
      }
      if (s.session && s.session.status !== 'ready') return false
      await new Promise(r => setTimeout(r, 200))
    }
    return false
  }

  private async ensureMic(): Promise<boolean> {
    if (!this.mic) {
      this.store.update({ micError: 'No glasses connected: open COURTCUE from the Even app or the simulator.' })
      return false
    }
    const res = await this.mic.start()
    this.store.update({ micOn: res.ok, micError: res.ok ? '' : res.error ?? 'Microphone unavailable' })
    this.client?.micState(res.ok, 'glasses')
    return res.ok
  }

  private async stopMic(): Promise<void> {
    if (!this.mic?.on) return
    await this.mic.stop()
    this.store.update({ micOn: false })
    this.client?.micState(false, 'glasses')
  }

  pause(via = 'touch'): void {
    void this.stopMic() // the glasses mic goes off immediately, before the server answers
    this.client?.pause(via)
  }

  resume(via = 'touch'): void {
    const s = this.store.state.session
    if (s?.mode === 'live_mic') void this.ensureMic().then(ok => ok && this.client?.resume(via))
    else this.client?.resume(via)
  }

  end(): void {
    void this.stopMic()
    this.client?.end()
  }

  command(intent: Intent, via = 'touch'): void {
    const cue = currentCue(this.store.state)
    this.client?.command(intent, cue?.id ?? null, via)
  }

  typed(text: string): void {
    this.client?.typed(text)
  }

  // --- server messages ----------------------------------------------------

  private onMessage(msg: ServerMsg): void {
    const st = this.store.state
    switch (msg.type) {
      case 'state': {
        const cues = msg.cues
        this.store.update({
          session: msg.session,
          glossarySize: msg.glossary_size,
          serverListening: msg.listening,
          sttAvailable: msg.stt.available,
          sttMessage: msg.stt.message ?? '',
          aiAvailable: msg.ai.available,
          cues,
          shownId: msg.current_cue_id ?? cues[cues.length - 1]?.id ?? null,
          browseIndex: null,
          newSince: 0,
        })
        // WebView reloaded or reconnected mid-session: re-arm the mic.
        if (msg.session.status === 'live' && msg.session.mode === 'live_mic' && this.mic && !this.mic.on) void this.ensureMic()
        break
      }
      case 'status': {
        if (!st.session) return
        const session = { ...st.session, status: msg.status, mode: msg.mode }
        this.store.update({
          session,
          serverListening: msg.listening,
          sttAvailable: msg.stt.available,
          sttMessage: msg.stt.message ?? '',
          aiAvailable: msg.ai.available,
          statusMessage: msg.message || st.statusMessage,
        })
        if (msg.status === 'paused' || msg.status === 'ended') void this.stopMic()
        if (msg.status === 'live' && msg.mode === 'live_mic' && this.mic && !this.mic.on) void this.ensureMic()
        break
      }
      case 'cue':
        this.store.update(s => {
          s.cues.push(msg.cue)
          if (s.cues.length > 200) s.cues.splice(0, s.cues.length - 200)
        })
        this.present(msg.cue)
        break
      case 'cue_update':
        this.store.update(s => {
          const i = s.cues.findIndex(c => c.id === msg.cue.id)
          if (i >= 0) s.cues[i] = msg.cue
        })
        break
      case 'detail':
        this.openDetail(msg.cue_id, msg.view)
        break
      case 'nav':
        if (msg.action === 'previous') this.historyStep(-1)
        else if (msg.action === 'next') this.historyStep(1)
        else this.openDetail(currentCue(st)?.id ?? null, 'define')
        break
      case 'toast':
        this.store.update({ toast: { text: msg.text, until: Date.now() + 2500 } })
        break
      case 'demo_line':
        this.store.update({ lastDemoLine: { speaker: msg.speaker, text: msg.text } })
        break
      case 'ended':
        void this.stopMic()
        this.queue = []
        this.store.update(s => {
          s.summary = msg.summary
          s.view = 'live'
          if (s.session) s.session = { ...s.session, status: msg.reason === 'interrupted' ? 'interrupted' : 'ended' }
        })
        break
      case 'error':
        this.store.update({ statusMessage: msg.message })
        break
    }
  }

  /** Put a new card on the lens, respecting dwell time and the reader's focus. */
  private present(cue: Cue): void {
    const s = this.store.state
    if (s.browseIndex !== null || s.view !== 'live') {
      this.store.update({ newSince: s.newSince + 1 })
      return
    }
    const wait = MIN_DWELL_MS - (Date.now() - this.lastShownAt)
    if (wait > 0 && s.shownId !== null) {
      this.queue.push(cue)
      if (this.queue.length > 2) this.queue.splice(0, this.queue.length - 2) // older ones stay in history
      if (this.dwellTimer === null) this.dwellTimer = window.setTimeout(() => this.flushQueue(), wait)
      return
    }
    this.lastShownAt = Date.now()
    this.store.update({ shownId: cue.id })
  }

  private flushQueue(): void {
    this.dwellTimer = null
    const next = this.queue.shift()
    if (!next) return
    this.lastShownAt = Date.now()
    this.store.update({ shownId: next.id })
    if (this.queue.length) this.dwellTimer = window.setTimeout(() => this.flushQueue(), MIN_DWELL_MS)
  }

  // --- navigation ---------------------------------------------------------

  private openDetail(cueId: number | null, view: (typeof DETAIL_ORDER)[number]): void {
    const s = this.store.state
    const idx = s.cues.findIndex(c => c.id === cueId)
    this.store.update(st => {
      st.view = 'detail'
      st.detail = view
      if (idx >= 0 && cueId !== st.shownId) st.browseIndex = idx
    })
    this.armDetailTimeout()
  }

  private armDetailTimeout(): void {
    if (this.detailTimer !== null) clearTimeout(this.detailTimer)
    this.detailTimer = window.setTimeout(() => this.backToLive(), DETAIL_TIMEOUT_MS)
  }

  private backToLive(): void {
    if (this.detailTimer !== null) clearTimeout(this.detailTimer)
    this.detailTimer = null
    this.store.update(s => {
      s.view = 'live'
      if (s.browseIndex === null && s.newSince) {
        s.shownId = s.cues[s.cues.length - 1]?.id ?? s.shownId
        s.newSince = 0
      }
    })
  }

  private historyStep(dir: -1 | 1): void {
    this.store.update(s => {
      const head = s.cues.length - 1
      if (head < 0) return
      const shown = s.cues.findIndex(c => c.id === s.shownId)
      const from = s.browseIndex ?? (shown >= 0 ? shown : head)
      const next = Math.max(0, Math.min(head, from + dir))
      if (dir > 0 && next >= head) {
        // Reached the newest card: back to live following.
        s.browseIndex = null
        s.shownId = s.cues[head].id
        s.newSince = 0
        return
      }
      s.browseIndex = next
    })
    this.armBrowseTimeout()
  }

  /** A forgotten swipe must not leave an old card on the lens: return to live. */
  private armBrowseTimeout(): void {
    if (this.browseTimer !== null) clearTimeout(this.browseTimer)
    this.browseTimer = window.setTimeout(() => {
      this.browseTimer = null
      if (this.store.state.view !== 'live' || this.store.state.browseIndex === null) return
      this.store.update(s => {
        s.browseIndex = null
        s.shownId = s.cues[s.cues.length - 1]?.id ?? s.shownId
        s.newSince = 0
      })
    }, BROWSE_TIMEOUT_MS)
  }

  // --- gestures -----------------------------------------------------------

  private onGesture(g: Gesture): void {
    const s = this.store.state
    if (g.kind === 'exit') {
      // The user confirmed exit in the system dialog: stop everything.
      void this.stopMic()
      this.client?.end()
      return
    }
    if (g.kind === 'menu') return this.onMenu(g.itemId)

    if (s.view === 'actions') {
      if (g.kind === 'select') this.runAction(actionItems(s)[g.index]?.id ?? 'back')
      else if (g.kind === 'double') this.store.update({ view: 'live' })
      return
    }

    const sess = s.session
    const live = sess && (sess.status === 'live' || sess.status === 'paused')
    if (!live) {
      // Root page: idle / ready / ended.
      if (g.kind === 'double') void this.lens?.exit()
      else if (g.kind === 'tap' && sess?.status === 'ready') void this.start('live_mic')
      return
    }

    switch (g.kind) {
      case 'tap':
        if (s.view === 'detail') this.backToLive()
        else if (currentCue(s)) this.openDetail(currentCue(s)!.id, 'define')
        break
      case 'double':
        this.store.update({ view: 'actions' })
        break
      case 'hold':
        if (sess!.status === 'paused') this.resume(g.source)
        else this.pause(g.source)
        break
      case 'up':
        if (s.view === 'detail') this.cycleDetail(-1)
        else this.historyStep(-1)
        break
      case 'down':
        if (s.view === 'detail') this.cycleDetail(1)
        else this.historyStep(1)
        break
    }
  }

  private cycleDetail(dir: number): void {
    const i = DETAIL_ORDER.indexOf(this.store.state.detail)
    const next = DETAIL_ORDER[(i + dir + DETAIL_ORDER.length) % DETAIL_ORDER.length]
    this.store.update({ detail: next })
    this.armDetailTimeout()
  }

  private onMenu(itemId: number): void {
    switch (itemId) {
      case MENU.SAVE: return this.command('save', 'menu')
      case MENU.EXPLAIN: return this.command('define', 'menu')
      case MENU.CLARIFY: return this.command('clarify', 'menu')
      case MENU.PAUSE: return this.pause('menu')
      case MENU.RESUME: return this.resume('menu')
      case MENU.END: return this.end()
    }
  }

  runAction(id: ActionId): void {
    this.store.update({ view: 'live' })
    switch (id) {
      case 'save': return this.command('save')
      case 'explain': return this.command('define')
      case 'clarify': return this.command('clarify')
      case 'pause': return this.pause()
      case 'resume': return this.resume()
      case 'end': return this.end()
      case 'exit': void this.lens?.exit(); return
      case 'start': void this.start('live_mic'); return
      case 'back': return
    }
  }

  private onVisible(): void {
    if (document.visibilityState !== 'visible') return
    // Android may suspend the WebView; re-arm the mic if the session is live.
    const s = this.store.state.session
    if (s?.status === 'live' && s.mode === 'live_mic' && this.mic && !this.mic.on) void this.ensureMic()
    if (this.client && this.client.connection !== 'open') this.client.connect()
  }
}

function remember(key: string, value: string, bridge: EvenAppBridge | null): void {
  try {
    if (value) localStorage.setItem(key, value)
    else localStorage.removeItem(key)
  } catch {
    /* storage unavailable */
  }
  void bridge?.setLocalStorage(key, value).catch(() => undefined)
}
