// Single app state shared by the lens and the phone UI.

import type { Connection } from './live'
import type { Cue, DetailView, SessionMeta, Summary } from './types'

export interface AppState {
  conn: Connection | 'none'
  apiUrl: string
  session: SessionMeta | null
  glossarySize: number
  serverListening: boolean
  sttAvailable: boolean
  sttMessage: string
  aiAvailable: boolean
  statusMessage: string
  micOn: boolean
  micError: string
  lastAudioAt: number
  cues: Cue[]
  shownId: number | null // card currently on the lens (live view)
  browseIndex: number | null // index into cues when swiping through history
  newSince: number // cues that arrived while browsing / in detail
  view: 'live' | 'detail' | 'actions'
  detail: DetailView
  toast: { text: string; until: number } | null
  summary: Summary | null
  lastDemoLine: { speaker: string; text: string } | null
  hasBridge: boolean
}

export function initialState(apiUrl: string, hasBridge: boolean): AppState {
  return {
    conn: 'none',
    apiUrl,
    session: null,
    glossarySize: 0,
    serverListening: false,
    sttAvailable: false,
    sttMessage: '',
    aiAvailable: false,
    statusMessage: '',
    micOn: false,
    micError: '',
    lastAudioAt: 0,
    cues: [],
    shownId: null,
    browseIndex: null,
    newSince: 0,
    view: 'live',
    detail: 'define',
    toast: null,
    summary: null,
    lastDemoLine: null,
    hasBridge,
  }
}

type Listener = (s: AppState) => void

export class Store {
  private listeners = new Set<Listener>()
  private scheduled = false

  constructor(public state: AppState) {}

  update(patch: Partial<AppState> | ((s: AppState) => void)): void {
    if (typeof patch === 'function') patch(this.state)
    else Object.assign(this.state, patch)
    // Coalesce bursts (several cues in one utterance) into one render.
    if (this.scheduled) return
    this.scheduled = true
    queueMicrotask(() => {
      this.scheduled = false
      for (const l of this.listeners) l(this.state)
    })
  }

  subscribe(l: Listener): () => void {
    this.listeners.add(l)
    return () => this.listeners.delete(l)
  }
}
