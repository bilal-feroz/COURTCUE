// What the lens shows, as data. `buildLens(state)` is pure: the G2 renderer
// turns it into SDK containers, and the browser preview draws the same spec,
// so what judges see in a browser is the same layout code the glasses run.
//
// Canvas 576 × 288, 27 px line height, one event-capturing container per
// page, container IDs 1..n in order, every container has a zOrderIndex.
// Inner height (height - 2 × padding) must be at least lines × 27 px, or the
// firmware treats the text as overflowing and draws a scrollbar.

import type { AppState } from '../state'
import type { Cue, DetailView } from '../types'
import { fitLines, oneLine, renderable } from './text'
import type { TileOptions } from './script'

export type Bright = 0 | 1 | 2 | 3 | 4

interface BoxBase { id: number; name: string; x: number; y: number; w: number; h: number; z: number }
export interface TextBox extends BoxBase {
  kind: 'text'
  content: string
  bright: Bright
  pad?: number
  border?: { width: number; color: number; radius: number }
  capture?: boolean
}
export interface ImageBox extends BoxBase {
  kind: 'image'
  tile: { text: string; opts: TileOptions } | null
}
export interface ListBox extends BoxBase {
  kind: 'list'
  items: string[]
  capture: true
}
export type Box = TextBox | ImageBox | ListBox
export interface LensPage {
  key: 'idle' | 'live' | 'detail' | 'actions' | 'ended'
  boxes: Box[]
  menu: { itemName: string; itemID: number }[] | null
}

export const W = 576
const INNER = 544

export const MENU = { SAVE: 1, EXPLAIN: 2, PAUSE: 3, RESUME: 4, CLARIFY: 5, END: 6 } as const
const CONTEXT_MENU = [
  { itemName: 'Save term', itemID: MENU.SAVE },
  { itemName: 'Explain term', itemID: MENU.EXPLAIN },
  { itemName: 'Other meaning', itemID: MENU.CLARIFY },
  { itemName: 'Pause listening', itemID: MENU.PAUSE },
  { itemName: 'Resume listening', itemID: MENU.RESUME },
  { itemName: 'End session', itemID: MENU.END },
]

export type ActionId = 'save' | 'explain' | 'clarify' | 'pause' | 'resume' | 'end' | 'exit' | 'back' | 'start'

const CATEGORY_SHORT: Record<string, string> = { medical: 'MED', legal: 'LEGAL', conference: 'CONF', general: 'GEN' }
const LANG_NAMES: Record<string, string> = { ar: 'Arabic', en: 'English', ur: 'Urdu', hi: 'Hindi', fr: 'French' }

// --- status -----------------------------------------------------------------

export function statusLeft(s: AppState): string {
  if (s.conn === 'offline' || s.conn === 'connecting') return s.session ? '△ OFFLINE · RECONNECTING' : '○ CONNECTING'
  const sess = s.session
  if (!sess) return 'COURTCUE'
  switch (sess.status) {
    case 'paused':
      return '■ PAUSED · MIC OFF'
    case 'ended':
    case 'interrupted':
      return '■ SESSION ENDED'
    case 'ready':
      return '○ READY · NOT LISTENING'
    case 'live':
      if (sess.mode === 'demo_script') return '▶ DEMO · SCRIPTED SPEECH'
      if (sess.mode === 'demo_audio') return '▶ DEMO · RECORDED AUDIO'
      if (sess.mode === 'typed') return '■ TYPED INPUT · MIC OFF'
      if (s.micError) return '△ MIC UNAVAILABLE'
      if (!s.sttAvailable) return '△ NO SPEECH RECOGNITION'
      if (isListening(s)) return '● LISTENING'
      return '○ MIC ON · NO AUDIO YET'
  }
  return ''
}

/** The listening dot is lit only when audio is really flowing and accepted. */
export function isListening(s: AppState): boolean {
  // Glasses side: frames from the G2 mic in the last 1.5 s, a live socket to
  // the server, and a server that has working speech recognition.
  // Observer side (no glasses mic here, e.g. the desktop console): trust the
  // server's own report, which is based on frames it actually received.
  if (s.session?.status !== 'live' || s.session.mode !== 'live_mic' || s.conn !== 'open') return false
  if (s.hasBridge) return s.micOn && Date.now() - s.lastAudioAt < 1500 && s.sttAvailable && !s.sttMessage
  return s.serverListening
}

function statusRight(s: AppState): string {
  const sess = s.session
  if (!sess) return ''
  const pair = `${sess.source_lang}-${sess.target_lang}`.toUpperCase()
  const cat = CATEGORY_SHORT[sess.category] ?? 'GEN'
  if (s.browseIndex !== null && s.cues.length) {
    const nw = s.newSince ? ` +${s.newSince}` : ''
    return `◀ ${s.browseIndex + 1}/${s.cues.length}${nw}`
  }
  if (s.newSince) return `+${s.newSince} NEW`
  return `${cat} ${pair}`
}

function statusBoxes(s: AppState): TextBox[] {
  return [
    { kind: 'text', id: 0, name: 'statusL', x: 0, y: 0, w: 392, h: 32, z: 0, pad: 2, bright: 3, content: oneLine(statusLeft(s), 380) },
    { kind: 'text', id: 0, name: 'statusR', x: 392, y: 0, w: 184, h: 32, z: 0, pad: 2, bright: 2, content: oneLine(statusRight(s), 172) },
  ]
}

function hintBox(s: AppState, fallback: string): TextBox {
  const toast = s.toast && s.toast.until > Date.now() ? `★ ${s.toast.text.toUpperCase()}` : ''
  return {
    kind: 'text', id: 0, name: 'hint', x: 0, y: 252, w: W, h: 36, z: 0, pad: 4,
    bright: toast ? 4 : 1, content: oneLine(toast || fallback, 560),
  }
}

// --- helpers ----------------------------------------------------------------

/** The non-Latin string to draw as an image, if any, and the Latin term line. */
export function splitScripts(cue: Cue): { termLine: string; imageText: string; latinEquivalent: string } {
  const termOk = renderable(cue.term)
  const eqOk = !cue.equivalent || renderable(cue.equivalent)
  if (!termOk && eqOk) {
    // Arabic-source session: show the English equivalent as the term line and
    // draw what was heard (Arabic) in the image.
    return { termLine: cue.equivalent || cue.heard, imageText: cue.term, latinEquivalent: '' }
  }
  return {
    termLine: cue.term,
    imageText: eqOk ? '' : cue.equivalent,
    latinEquivalent: eqOk ? cue.equivalent : '',
  }
}

function termText(cue: Cue): string {
  const { termLine } = splitScripts(cue)
  const marks = `${cue.uncertain ? '  ?' : ''}${cue.saved ? '  ★' : ''}`
  return oneLine(displayCase(termLine), INNER - 40) + marks
}

/** Uppercase for glanceability, but keep abbreviations like HbA1c or eGFR intact. */
export function displayCase(term: string): string {
  return /[a-z][A-Z]|\d/.test(term) ? term : term.toUpperCase()
}

function tagText(cue: Cue): string {
  const parts = [cue.label]
  if (cue.kind === 'ai' || (cue.kind !== 'unknown' && cue.kind !== 'pending' && cue.verification !== 'verified')) {
    parts.push('UNVERIFIED')
  }
  if (cue.expansion) parts.push(cue.expansion)
  // The AI label already says "not from your glossary"; don't repeat it.
  else if (cue.uncertain && cue.why_uncertain && cue.kind !== 'unknown' && cue.kind !== 'ai') parts.push(cue.why_uncertain)
  return oneLine(parts.join(' · '), INNER)
}

export function currentCue(s: AppState): Cue | null {
  if (!s.cues.length) return null
  if (s.browseIndex !== null) return s.cues[s.browseIndex] ?? null
  return s.cues.find(c => c.id === s.shownId) ?? null
}

const EQUIV_TILE: TileOptions = { width: 288, height: 56, maxFont: 32, minFont: 18, align: 'right', bold: true }
const EQUIV_TILE_BIG: TileOptions = { width: 288, height: 64, maxFont: 40, minFont: 20, align: 'right', bold: true }

// --- pages ------------------------------------------------------------------

export function buildLens(s: AppState): LensPage {
  if (s.view === 'actions') return number(actionsPage(s))
  if (!s.session || s.conn === 'offline' && !s.cues.length) return number(idlePage(s))
  if (s.session.status === 'ended' || s.session.status === 'interrupted') return number(endedPage(s))
  const cue = currentCue(s)
  if (s.session.status === 'ready' || !cue) return number(s.session.status === 'ready' ? idlePage(s) : waitingPage(s))
  if (s.view === 'detail') return number(detailPage(s, cue, s.detail))
  return number(livePage(s, cue))
}

function number(page: LensPage): LensPage {
  page.boxes.forEach((b, i) => {
    b.id = i + 1
    b.z = i + 1
  })
  return page
}

function captureLayer(): TextBox {
  return { kind: 'text', id: 0, name: 'capture', x: 0, y: 0, w: W, h: 288, z: 0, bright: 0, content: ' ', capture: true }
}

function frameBox(h = 212): TextBox {
  return { kind: 'text', id: 0, name: 'frame', x: 4, y: 34, w: 568, h, z: 0, bright: 1, content: ' ', border: { width: 1, color: 6, radius: 8 } }
}

function livePage(s: AppState, cue: Cue): LensPage {
  const density = s.session?.density ?? 'standard'
  const { imageText, latinEquivalent } = splitScripts(cue)
  const lines: string[] = []
  if (latinEquivalent) lines.push(`= ${latinEquivalent}`)
  if (density !== 'minimal' || cue.kind === 'unknown' || cue.kind === 'pending') lines.push(cue.definition)
  if (density === 'detailed' && cue.pronunciation) lines.push(`say: ${cue.pronunciation}`)
  const hint =
    s.session?.status === 'paused' ? 'HOLD to resume listening'
    : cue.kind === 'unknown' && !cue.saved ? 'TAP details   2×TAP menu ▶ Save   HOLD pause'
    : 'TAP details   ▲▼ history   HOLD pause   2×TAP menu'
  return {
    key: 'live',
    menu: CONTEXT_MENU,
    boxes: [
      captureLayer(),
      frameBox(),
      ...statusBoxes(s),
      { kind: 'text', id: 0, name: 'term', x: 14, y: 42, w: 548, h: 34, z: 0, pad: 2, bright: 4, content: termText(cue) },
      { kind: 'image', id: 0, name: 'equiv', x: 276, y: 78, w: 288, h: 56, z: 0, tile: imageText ? { text: imageText, opts: EQUIV_TILE } : null },
      { kind: 'text', id: 0, name: 'body', x: 14, y: 138, w: 548, h: 64, z: 0, pad: 2, bright: 3, content: fitLines(lines.join('\n'), INNER - 8, 2) },
      { kind: 'text', id: 0, name: 'tag', x: 14, y: 206, w: 548, h: 34, z: 0, pad: 2, bright: 2, content: tagText(cue) },
      hintBox(s, hint),
    ],
  }
}

export const DETAIL_ORDER: DetailView[] = ['define', 'translate', 'pronounce', 'clarify']

function detailBody(cue: Cue, view: DetailView, targetLang: string): string {
  const { latinEquivalent, imageText } = splitScripts(cue)
  switch (view) {
    case 'define': {
      if (cue.kind === 'unknown') {
        const why = cue.reason ? `${cue.reason.charAt(0).toUpperCase()}${cue.reason.slice(1)}.` : ''
        const next = cue.saved ? 'Saved for review.' : 'Save for review?  2×TAP menu ▶ Save'
        const ai = cue.caution ? `AI: ${cue.caution}\n` : ''
        return `Not in your glossary. No reliable definition available.\n${ai}${why}\n${next}`
      }
      if (cue.kind === 'pending') return 'Looking up an explanation…\nIt will be marked AI · unverified.'
      const def = cue.detail || cue.definition || 'No definition available.'
      if (cue.kind === 'ai') {
        // AI text is never presented as verified; any caution comes first.
        return `${cue.caution ? `Check: ${cue.caution}\n` : ''}${def}\nAI explanation, not verified.`
      }
      return `${def}\n${cue.source ? `Source: ${cue.source}` : ''}`
    }
    case 'translate':
      if (latinEquivalent) return `= ${latinEquivalent}\n${LANG_NAMES[targetLang] ?? targetLang}`
      if (imageText) return `${LANG_NAMES[targetLang] ?? targetLang} equivalent shown above.\n${cue.verification === 'verified' ? 'Verified' : 'Not professionally verified'}`
      return 'No target-language equivalent yet.\nSave it and add one after the session.'
    case 'pronounce':
      return cue.pronunciation ? `Say: ${cue.pronunciation}` : 'No pronunciation guide yet.'
    case 'clarify':
      if (!cue.alternatives.length) return cue.why_uncertain || 'Only one meaning in your glossary.'
      return ['Other meanings:', ...cue.alternatives.map((a, i) => `${i + 1}. ${a.definition}`)].join('\n')
  }
}

function detailPage(s: AppState, cue: Cue, view: DetailView): LensPage {
  const { imageText } = splitScripts(cue)
  // The equivalent is drawn big in the translate view; the define view keeps
  // all its height for the explanation (the live card already shows the Arabic).
  const showImage = Boolean(imageText) && view === 'translate'
  const label = view.toUpperCase()
  return {
    key: 'detail',
    menu: CONTEXT_MENU,
    boxes: [
      captureLayer(),
      frameBox(),
      ...statusBoxes(s),
      { kind: 'text', id: 0, name: 'term', x: 14, y: 42, w: 548, h: 34, z: 0, pad: 2, bright: 4, content: termText(cue) },
      // Tile size must equal the container size, or the SDK crops the image to fit.
      { kind: 'image', id: 0, name: 'equiv', x: 276, y: 78, w: EQUIV_TILE_BIG.width, h: EQUIV_TILE_BIG.height, z: 0, tile: showImage ? { text: imageText, opts: EQUIV_TILE_BIG } : null },
      { kind: 'text', id: 0, name: 'body', x: 14, y: showImage ? 144 : 80, w: 548, h: showImage ? 64 : 128, z: 0, pad: 2, bright: 3, content: fitLines(detailBody(cue, view, s.session?.target_lang ?? 'ar'), INNER - 8, showImage ? 2 : 4) },
      { kind: 'text', id: 0, name: 'tag', x: 14, y: 210, w: 548, h: 32, z: 0, pad: 2, bright: 2, content: oneLine(`${label} · ${tagText(cue)}`, INNER) },
      hintBox(s, 'TAP back   ▲▼ define / translate / pronounce'),
    ],
  }
}

function idlePage(s: AppState): LensPage {
  const sess = s.session
  let text: string
  if (s.conn === 'offline' || s.conn === 'connecting') {
    text = `Cannot reach the COURTCUE server.\n${s.apiUrl}\nRetrying automatically.\n\nCheck the server is running and on the same network.`
  } else if (!sess) {
    text = 'COURTCUE\nTerminology cues for interpreters\n\nChoose a session on your phone.\nIt starts only when you tap Start.'
  } else {
    text = `READY: ${sess.name}\nGlossary: ${s.glossarySize} terms · ${sess.source_lang.toUpperCase()}-${sess.target_lang.toUpperCase()}\n\nTAP to start listening (microphone on)\n2×TAP to exit`
  }
  return {
    key: 'idle',
    menu: null,
    boxes: [
      ...statusBoxes(s),
      { kind: 'text', id: 0, name: 'main', x: 0, y: 40, w: W, h: 248, z: 0, pad: 10, bright: 3, content: fitLines(text, 540, 8), capture: true },
    ],
  }
}

function waitingPage(s: AppState): LensPage {
  const live = s.session?.status === 'live'
  const lines = live
    ? ['Listening for terminology.', '', 'Cards appear here, one at a time.', 'No transcript is shown or stored.']
    : ['Paused. The microphone is off.', '', 'HOLD to resume listening.']
  return {
    key: 'live',
    menu: CONTEXT_MENU,
    boxes: [
      captureLayer(),
      frameBox(),
      ...statusBoxes(s),
      { kind: 'text', id: 0, name: 'term', x: 14, y: 42, w: 548, h: 34, z: 0, pad: 2, bright: 2, content: s.session?.name ? oneLine(s.session.name.toUpperCase(), INNER) : '' },
      { kind: 'image', id: 0, name: 'equiv', x: 276, y: 78, w: 288, h: 56, z: 0, tile: null },
      { kind: 'text', id: 0, name: 'body', x: 14, y: 92, w: 548, h: 112, z: 0, pad: 2, bright: 2, content: fitLines(lines.join('\n'), INNER - 8, 4) },
      { kind: 'text', id: 0, name: 'tag', x: 14, y: 206, w: 548, h: 34, z: 0, pad: 2, bright: 1, content: `Glossary: ${s.glossarySize} terms` },
      hintBox(s, live ? 'HOLD pause   2×TAP menu' : 'HOLD resume   2×TAP menu'),
    ],
  }
}

function endedPage(s: AppState): LensPage {
  const c = s.summary?.counts
  const text = c
    ? `SESSION ENDED\n\n${c.terms_detected} terms shown · ${c.glossary_matches} from glossary\n${c.unknown_terms} unknown · ${c.saved} saved for review\n\nReview them on your phone.\n2×TAP to exit`
    : 'SESSION ENDED\n\nReview it on your phone.\n2×TAP to exit'
  return {
    key: 'ended',
    menu: null,
    boxes: [
      ...statusBoxes(s),
      { kind: 'text', id: 0, name: 'main', x: 0, y: 40, w: W, h: 248, z: 0, pad: 10, bright: 3, content: fitLines(text, 540, 8), capture: true },
    ],
  }
}

export function actionItems(s: AppState): { label: string; id: ActionId }[] {
  const cue = currentCue(s)
  const items: { label: string; id: ActionId }[] = []
  if (cue) items.push({ label: cue.saved ? 'Saved for review' : 'Save term for review', id: 'save' })
  if (cue && (cue.kind === 'unknown') && s.aiAvailable) items.push({ label: 'Explain with AI (unverified)', id: 'explain' })
  if (cue && cue.alternatives.length) items.push({ label: 'Other meaning', id: 'clarify' })
  if (s.session?.status === 'paused') items.push({ label: 'Resume listening', id: 'resume' })
  else if (s.session?.status === 'live') items.push({ label: 'Pause listening', id: 'pause' })
  items.push({ label: 'End session', id: 'end' })
  items.push({ label: 'Exit COURTCUE', id: 'exit' })
  items.push({ label: 'Back', id: 'back' })
  return items
}

function actionsPage(s: AppState): LensPage {
  const cue = currentCue(s)
  return {
    key: 'actions',
    menu: null,
    boxes: [
      { kind: 'text', id: 0, name: 'title', x: 0, y: 0, w: W, h: 36, z: 0, pad: 4, bright: 3, content: oneLine(`MENU${cue ? ` · ${displayCase(splitScripts(cue).termLine)}` : ''}`, 560) },
      { kind: 'list', id: 0, name: 'actions', x: 8, y: 40, w: 560, h: 208, z: 0, items: actionItems(s).map(i => i.label), capture: true },
      { kind: 'text', id: 0, name: 'hint', x: 0, y: 252, w: W, h: 36, z: 0, pad: 4, bright: 1, content: 'TAP select   ▲▼ move   2×TAP back' },
    ],
  }
}
