// Shapes shared with the backend (courtcue/live/cards.py and runtime.py).

export type CueKind = 'glossary' | 'reusable' | 'pending' | 'ai' | 'unknown'

export interface Cue {
  id: number
  kind: CueKind
  label: string
  term: string
  heard: string
  equivalent: string
  target_lang: string
  definition: string
  detail: string
  pronunciation: string
  category: string
  expansion: string
  context_note: string
  source: string
  verification: string
  match_type: string
  confidence: number
  uncertain: boolean
  why_uncertain: string
  alternatives: { definition: string; equivalent: string; category: string }[]
  offset_s: number
  saved: boolean
  reason: string
  caution: string
}

export type Mode = 'live_mic' | 'demo_script' | 'demo_audio' | 'typed'
export type SessionStatus = 'ready' | 'live' | 'paused' | 'ended' | 'interrupted'
export type Density = 'minimal' | 'standard' | 'detailed'
export type Intent =
  | 'define' | 'translate' | 'pronounce' | 'save' | 'previous' | 'next'
  | 'repeat' | 'clarify' | 'pause' | 'resume'
export type DetailView = 'define' | 'translate' | 'pronounce' | 'clarify'

export interface SessionMeta {
  id: number
  name: string
  category: string
  source_lang: string
  target_lang: string
  density: Density
  save_unknown: boolean
  use_ai: boolean
  glossary_id: number | null
  status: SessionStatus
  mode: Mode | null
}

export interface Capability {
  provider?: string
  available: boolean
  message?: string
}

export interface Summary {
  session_id: number
  name: string
  category: string
  status: string
  mode: string | null
  duration_s: number
  wall_duration_s: number | null
  counts: {
    terms_detected: number
    glossary_matches: number
    unknown_terms: number
    saved: number
    low_confidence: number
    hidden_low_confidence: number
    repeats_suppressed: number
  }
  detected: SummaryItem[]
  unknown: SummaryItem[]
  saved: SummaryItem[]
  low_confidence: SummaryItem[]
}

export interface SummaryItem {
  id: number
  term: string
  heard: string
  match_type: string
  source: string
  confidence: number
  uncertain: boolean
  saved: boolean
  offset_s: number
  label: string
  definition: string
  equivalent: string
  displayed: boolean
  input: string
}

export type ServerMsg =
  | { type: 'state'; session: SessionMeta; listening: boolean; mic_on: boolean; stt: Capability; ai: Capability; glossary_size: number; cues: Cue[]; current_cue_id: number | null }
  | { type: 'status'; status: SessionStatus; mode: Mode | null; listening: boolean; mic_on: boolean; message: string; stt: Capability; ai: Capability }
  | { type: 'cue'; cue: Cue }
  | { type: 'cue_update'; cue: Cue }
  | { type: 'detail'; cue_id: number; view: DetailView; via: string }
  | { type: 'nav'; action: 'previous' | 'next' | 'repeat'; via: string }
  | { type: 'toast'; text: string }
  | { type: 'demo_line'; speaker: string; text: string }
  | { type: 'ended'; reason: string; summary: Summary }
  | { type: 'error'; message: string; fatal?: boolean }
  | { type: 'pong'; t: number }
