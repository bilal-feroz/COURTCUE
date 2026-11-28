// Companion UI: runs on the phone inside the Even Realities app (setup before
// a session, review after), and in a desktop browser as a console for
// glossary work and demos. The interpreter never needs it *during* a session:
// everything live happens on the glasses.

import { ApiError, del, get, patch, post } from '../api'
import { apiBase, setApiBase } from '../config'
import type { Controller } from '../controller'
import { LensPreview } from '../lens/preview'
import { isListening } from '../lens/model'
import type { AppState } from '../state'
import type { Mode, SessionMeta, Summary, SummaryItem } from '../types'
import { clear, fmtDuration, fmtOffset, h, LANGS } from './dom'

type Screen = 'home' | 'prepare' | 'live' | 'review' | 'settings'

interface Health { ok: boolean; stt: { provider: string; available: boolean; message: string }; ai: { available: boolean; model: string | null } }
interface Sample { key: string; name: string; session_name: string; category: string; source_lang: string; target_lang: string; description: string; term_count: number; glossary_id: number }
interface GlossaryInfo { id: number; name: string; category: string; source_lang: string; target_lang: string; is_reusable: boolean; origin: string; term_count: number }
interface Term { id: number; term: string; target_equivalent: string; definition: string; pronunciation: string; category: string; abbreviation: string; verification: string; requires_context: boolean }
interface Unknown { id: number; session_id: number; surface: string; ai_term: string; guessed_category: string; reason: string; ai_definition: string; ai_equivalent: string; ai_pronunciation: string; ai_confidence: number; status: string; saved_by_user: boolean; verified_definition: string; verified_equivalent: string; verified_pronunciation: string; snippet: string | null }

export class Companion {
  private root: HTMLElement
  private screen: Screen = 'home'
  private sessionId: number | null = null
  private health: Health | null = null
  private healthError = ''
  private preview = new LensPreview()
  private body!: HTMLElement
  private liveBox: HTMLElement | null = null
  private consent = false

  constructor(private ctl: Controller) {
    this.root = document.querySelector<HTMLElement>('#app')!
    ctl.onPage(page => void this.preview.draw(page))
    ctl.store.subscribe(s => this.onState(s))
  }

  async mount(restoreId: number | null): Promise<void> {
    await this.loadHealth()
    if (restoreId) {
      try {
        const s = await get<SessionMeta>(`/api/sessions/${restoreId}`)
        this.sessionId = s.id
        this.ctl.openSession(s.id)
        this.screen = s.status === 'live' || s.status === 'paused' ? 'live' : s.status === 'ready' ? 'prepare' : 'review'
      } catch {
        this.ctl.closeSession()
      }
    }
    this.draw()
  }

  private async loadHealth() {
    try {
      this.health = await get<Health>('/api/health')
      this.healthError = ''
    } catch (e) {
      this.health = null
      this.healthError = (e as Error).message
    }
  }

  go(screen: Screen) {
    this.screen = screen
    this.draw()
  }

  private draw() {
    clear(this.root)
    this.liveBox = null
    const nav = (s: Screen, label: string) =>
      h('button', { class: this.screen === s ? 'on' : '', onclick: () => this.go(s) }, label)
    this.root.append(
      h('div', { class: 'top' },
        h('div', { class: 'brand' }, h('b', {}, 'COURTCUE'), h('span', {}, 'terminology cues for interpreters')),
        h('div', { class: 'nav' },
          nav('home', 'Sessions'),
          this.sessionId ? nav('prepare', 'Glossary') : null,
          this.sessionId ? nav('live', 'Live') : null,
          this.sessionId ? nav('review', 'Review') : null,
          nav('settings', 'Privacy & settings'),
        ),
      ),
      this.capabilities(),
    )
    this.body = h('div')
    this.root.append(this.body)
    const render = { home: () => this.home(), prepare: () => this.prepare(), live: () => this.live(), review: () => this.review(), settings: () => this.settings() }[this.screen]
    void render().catch(e => this.body.append(h('p', { class: 'error' }, (e as Error).message)))
  }

  private capabilities(): HTMLElement {
    const st = this.ctl.store.state
    if (this.healthError) {
      return h('div', { class: 'caps' }, h('span', { class: 'chip bad' }, `Server unreachable: ${apiBase()}`), h('button', { class: 'btn slim', onclick: async () => { await this.loadHealth(); this.draw() } }, 'Retry'))
    }
    const hl = this.health
    return h('div', { class: 'caps' },
      h('span', { class: `chip ${st.hasBridge ? 'ok' : 'warn'}` }, st.hasBridge ? 'Glasses connected (Even app / simulator)' : 'Browser console: no glasses'),
      hl ? h('span', { class: `chip ${hl.stt.available ? 'ok' : 'warn'}` }, hl.stt.available ? `Speech recognition: ${hl.stt.provider}` : `No speech recognition (${hl.stt.provider})`) : null,
      hl ? h('span', { class: `chip ${hl.ai.available ? 'ok' : 'warn'}` }, hl.ai.available ? `AI explanations: on (${hl.ai.model})` : 'AI explanations: off (no key)') : null,
    )
  }

  // --- home: pick or create a session --------------------------------------

  private async home() {
    const [samples, sessions, glossaries] = await Promise.all([
      get<Sample[]>('/api/samples'),
      get<SessionMeta[]>('/api/sessions'),
      get<GlossaryInfo[]>('/api/glossaries'),
    ])
    this.body.append(
      h('h2', {}, 'Start from a sample session'),
      h('div', { class: 'samples' }, ...samples.map(s =>
        h('div', { class: 'card sample' },
          h('div', {}, h('h3', {}, s.session_name), h('div', { class: 'meta' }, `${s.term_count} terms · ${s.source_lang.toUpperCase()} → ${s.target_lang.toUpperCase()} · ${s.category}`), h('p', { class: 'small muted' }, s.description)),
          h('button', { class: 'btn primary', onclick: () => this.quickstart(s.key) }, 'Use'),
        ),
      )),
      h('h2', {}, 'Or set up your own'),
      this.customForm(glossaries),
    )
    if (sessions.length) {
      this.body.append(h('h2', {}, 'Recent sessions'), h('div', { class: 'card' }, ...sessions.slice(0, 12).map(s =>
        h('div', { class: 'cue-row' },
          h('span', {}, `${s.name} `, h('span', { class: 'badge' }, s.status)),
          h('span', { class: 'row' },
            h('button', { class: 'btn slim', onclick: () => this.select(s, s.status === 'ready' ? 'prepare' : s.status === 'live' || s.status === 'paused' ? 'live' : 'review') }, 'Open'),
          ),
        ),
      )))
    }
  }

  private customForm(glossaries: GlossaryInfo[]): HTMLElement {
    const name = h('input', { type: 'text', placeholder: 'e.g. Cardiology follow-up, Room 4', value: '' })
    const category = h('select', {}, ...['medical', 'legal', 'conference', 'general'].map(c => h('option', { value: c }, c)))
    const src = h('select', {}, ...LANGS.map(([v, l]) => h('option', { value: v, selected: v === 'en' }, l)))
    const tgt = h('select', {}, ...LANGS.map(([v, l]) => h('option', { value: v, selected: v === 'ar' }, l)))
    const gloss = h('select', {}, h('option', { value: '' }, '(no session glossary)'), ...glossaries.filter(g => !g.is_reusable).map(g => h('option', { value: String(g.id) }, `${g.name} (${g.term_count})`)))
    const density = h('select', {}, h('option', { value: 'minimal' }, 'Minimal: term + equivalent'), h('option', { value: 'standard', selected: true }, 'Standard: + short definition'), h('option', { value: 'detailed' }, 'Detailed: + pronunciation'))
    const saveUnknown = h('input', { type: 'checkbox', checked: true })
    const useAi = h('input', { type: 'checkbox', checked: Boolean(this.health?.ai.available) })
    const err = h('p', { class: 'error' })
    return h('div', { class: 'card' },
      h('div', { class: 'grid2' },
        h('label', { class: 'field' }, 'Session name', name),
        h('label', { class: 'field' }, 'Category', category),
        h('label', { class: 'field' }, 'Source language', src),
        h('label', { class: 'field' }, 'Target language', tgt),
        h('label', { class: 'field' }, 'Session glossary', gloss),
        h('label', { class: 'field' }, 'Information density', density),
      ),
      h('label', { class: 'check' }, saveUnknown, 'Save unknown terms for review after the session'),
      h('label', { class: 'check' }, useAi, 'Explain unknown terms with AI (Claude). Only the term and its sentence are sent; results are marked unverified.'),
      err,
      h('div', { class: 'row' }, h('button', {
        class: 'btn primary', onclick: async () => {
          try {
            const s = await post<SessionMeta>('/api/sessions', {
              name: name.value.trim() || 'Untitled session', category: category.value, source_lang: src.value, target_lang: tgt.value,
              glossary_id: gloss.value ? Number(gloss.value) : null, density: density.value, save_unknown: saveUnknown.checked, use_ai: useAi.checked,
            })
            this.select(s, 'prepare')
          } catch (e) {
            err.textContent = (e as Error).message
          }
        },
      }, 'Create session')),
    )
  }

  private async quickstart(key: string) {
    const s = await post<SessionMeta>(`/api/sessions/quickstart/${key}`)
    this.select(s, 'prepare')
  }

  private select(s: SessionMeta, screen: Screen) {
    this.sessionId = s.id
    this.ctl.openSession(s.id)
    this.go(screen)
  }

  // --- prepare: review the glossary, then start ----------------------------

  private async prepare() {
    const sess = await get<SessionMeta>(`/api/sessions/${this.sessionId}`)
    const g = sess.glossary_id ? await get<{ glossary: GlossaryInfo; terms: Term[] }>(`/api/glossaries/${sess.glossary_id}`) : null
    this.body.append(
      h('div', { class: 'card' },
        h('h3', {}, sess.name),
        h('p', { class: 'muted small' }, `${sess.category} · ${sess.source_lang.toUpperCase()} → ${sess.target_lang.toUpperCase()} · density ${sess.density} · unknown terms ${sess.save_unknown ? 'saved' : 'not saved'} · AI ${sess.use_ai ? 'on' : 'off'}`),
        this.startControls(sess),
      ),
    )
    if (!g) {
      this.body.append(h('p', { class: 'muted' }, 'This session has no glossary. Unknown-term detection still works; your reusable "My verified terms" glossary is always consulted.'))
      return
    }
    this.body.append(
      h('h2', {}, `Glossary · ${g.glossary.name} · ${g.terms.length} terms`),
      h('div', { class: 'card', style: 'overflow-x:auto' }, h('table', {},
        h('thead', {}, h('tr', {}, h('th', {}, 'Term'), h('th', {}, 'Equivalent'), h('th', {}, 'Lens definition'), h('th', {}, 'Say'), h('th', {}, 'Status'))),
        h('tbody', {}, ...g.terms.map(t => this.termRow(t))),
      )),
      this.addTermForm(g.glossary.id),
      this.importForms(g.glossary.id),
    )
  }

  private startControls(sess: SessionMeta): HTMLElement {
    const st = this.ctl.store.state
    if (sess.status === 'ended' || sess.status === 'interrupted') {
      return h('div', { class: 'row' }, h('span', { class: 'badge' }, 'Session ended'), h('button', { class: 'btn', onclick: () => this.go('review') }, 'Open review'))
    }
    if (sess.status === 'live' || sess.status === 'paused') {
      return h('div', { class: 'row' }, h('button', { class: 'btn primary', onclick: () => this.go('live') }, 'Go to live controls'))
    }
    const consent = h('input', { type: 'checkbox', checked: this.consent, onchange: (e: Event) => { this.consent = (e.target as HTMLInputElement).checked; startMic.disabled = !this.canMic() } })
    const startMic = h('button', { class: 'btn primary', disabled: !this.canMic(), onclick: () => this.startMode('live_mic') }, 'Start listening (glasses mic)')
    return h('div', {},
      h('div', { class: 'notice' },
        h('label', { class: 'check' }, consent,
          'I will tell the participants that terminology assistance is active. While the session is live (not paused), the glasses microphone streams to my COURTCUE server for recognition. Audio and transcripts are not stored.'),
      ),
      !st.hasBridge ? h('p', { class: 'small muted' }, 'Live listening needs the glasses: open COURTCUE in the Even app or the Even Hub simulator. The demo modes below work anywhere.') : null,
      !this.health?.stt.available ? h('p', { class: 'small muted' }, `Speech recognition is not available on the server (${this.health?.stt.message || 'provider off'}). Use the scripted demo or typed input.`) : null,
      h('div', { class: 'row', style: 'margin-top:10px' },
        startMic,
        h('button', { class: 'btn', onclick: () => this.startMode('demo_script') }, 'Demo: scripted speech'),
        h('button', { class: 'btn', disabled: !this.health?.stt.available, onclick: () => this.startMode('demo_audio') }, 'Demo: recorded audio'),
        h('button', { class: 'btn', onclick: () => this.startMode('typed') }, 'Typed test input'),
      ),
    )
  }

  private canMic(): boolean {
    return this.consent && this.ctl.store.state.hasBridge && Boolean(this.health?.stt.available)
  }

  private async startMode(mode: Mode) {
    await this.ctl.start(mode)
    this.go('live')
  }

  private termRow(t: Term): HTMLElement {
    const row = h('tr', {},
      h('td', {}, h('b', {}, t.term), t.abbreviation && t.abbreviation !== t.term ? h('div', { class: 'small muted' }, t.abbreviation) : null, t.requires_context ? h('div', { class: 'small muted' }, 'needs context') : null),
      h('td', { class: 'ar' }, t.target_equivalent),
      h('td', {}, t.definition, h('div', { class: 'small muted' }, t.category)),
      h('td', { class: 'small' }, t.pronunciation),
      h('td', {},
        h('span', { class: `badge ${t.verification === 'verified' ? 'v' : ''}` }, t.verification),
        h('div', { class: 'row', style: 'margin-top:6px' },
          h('button', { class: 'btn slim', onclick: () => row.replaceWith(this.termEditor(t)) }, 'Edit'),
          h('button', { class: 'btn slim danger', onclick: async () => {
            if (!confirm(`Delete “${t.term}” from this glossary?`)) return
            await del(`/api/terms/${t.id}`)
            this.draw()
          } }, 'Delete'),
        ),
      ),
    )
    return row
  }

  /** Inline editor for one glossary term (the interpreter's own corrections). */
  private termEditor(t: Term): HTMLElement {
    const f = {
      term: h('input', { type: 'text', value: t.term }),
      eq: h('input', { type: 'text', value: t.target_equivalent, dir: 'auto' }),
      def: h('input', { type: 'text', value: t.definition, placeholder: 'Lens definition (≈ 5–8 words)' }),
      pron: h('input', { type: 'text', value: t.pronunciation, placeholder: 'Pronunciation' }),
      abbr: h('input', { type: 'text', value: t.abbreviation, placeholder: 'Abbreviation' }),
      cat: h('input', { type: 'text', value: t.category, placeholder: 'Category' }),
      ver: h('select', {}, ...['unverified', 'verified', 'needs_review'].map(v => h('option', { value: v, selected: v === t.verification }, v))),
    }
    const err = h('p', { class: 'error' })
    return h('tr', {}, h('td', { colspan: 5 },
      h('div', { class: 'grid2' }, f.term, f.eq, f.def, f.pron, f.abbr, f.cat),
      h('label', { class: 'field', style: 'margin-top:8px' }, 'Verification', f.ver),
      err,
      h('div', { class: 'row', style: 'margin-top:8px' },
        h('button', { class: 'btn primary', onclick: async () => {
          try {
            await patch(`/api/terms/${t.id}`, {
              term: f.term.value.trim(), target_equivalent: f.eq.value.trim(), definition: f.def.value.trim(),
              pronunciation: f.pron.value.trim(), abbreviation: f.abbr.value.trim(), category: f.cat.value.trim(),
              verification: f.ver.value,
            })
            this.draw()
          } catch (e) { err.textContent = (e as Error).message }
        } }, 'Save'),
        h('button', { class: 'btn', onclick: () => this.draw() }, 'Cancel'),
      ),
    ))
  }

  private addTermForm(glossaryId: number): HTMLElement {
    const f = {
      term: h('input', { type: 'text', placeholder: 'Term (as spoken)' }),
      eq: h('input', { type: 'text', placeholder: 'Target-language equivalent', dir: 'auto' }),
      def: h('input', { type: 'text', placeholder: 'Lens definition (≈ 5–8 words)' }),
      pron: h('input', { type: 'text', placeholder: 'Pronunciation, e.g. koh-luh-SIS' }),
      abbr: h('input', { type: 'text', placeholder: 'Abbreviation (optional)' }),
      cat: h('input', { type: 'text', placeholder: 'Category, e.g. medication' }),
    }
    const err = h('p', { class: 'error' })
    return h('details', { class: 'card' }, h('summary', {}, 'Add a term manually'),
      h('div', { class: 'grid2', style: 'margin-top:10px' }, f.term, f.eq, f.def, f.pron, f.abbr, f.cat), err,
      h('button', { class: 'btn', onclick: async () => {
        try {
          await post(`/api/glossaries/${glossaryId}/terms`, { term: f.term.value, target_equivalent: f.eq.value, definition: f.def.value, pronunciation: f.pron.value, abbreviation: f.abbr.value, category: f.cat.value })
          this.draw()
        } catch (e) { err.textContent = (e as Error).message }
      } }, 'Add term'),
    )
  }

  private importForms(glossaryId: number): HTMLElement {
    const csv = h('textarea', { placeholder: 'term,target_equivalent,definition,pronunciation,abbreviation,aliases\nEstimated GFR,معدل الترشيح الكبيبي,Kidney filtering rate,,eGFR,glomerular filtration rate' })
    const file = h('input', { type: 'file', accept: '.csv,text/csv' })
    const url = h('input', { type: 'url', placeholder: 'https://docs.google.com/spreadsheets/d/…' })
    const msg = h('p', { class: 'small' })
    file.addEventListener('change', async () => { if (file.files?.[0]) csv.value = await file.files[0].text() })
    return h('details', { class: 'card' }, h('summary', {}, 'Import terms (CSV or Google Sheet)'),
      h('p', { class: 'small muted' }, 'Columns: term (required), target_equivalent, definition, long_definition, pronunciation, category, abbreviation, expansion, aliases (| separated), context_keywords, requires_context, verification.'),
      file, csv,
      h('div', { class: 'row', style: 'margin:8px 0' }, h('button', { class: 'btn', onclick: async () => {
        try { const r = await post<{ imported: number }>(`/api/glossaries/${glossaryId}/import`, { csv: csv.value }); msg.textContent = `Imported ${r.imported} terms.`; setTimeout(() => this.draw(), 600) } catch (e) { msg.textContent = (e as Error).message }
      } }, 'Import CSV')),
      h('label', { class: 'field' }, 'Google Sheet link (shared "anyone with the link" or published as CSV)', url),
      h('div', { class: 'row', style: 'margin-top:8px' }, h('button', { class: 'btn', onclick: async () => {
        try { const r = await post<{ imported: number }>('/api/glossaries/import-sheet', { url: url.value, glossary_id: glossaryId }, 15000); msg.textContent = `Imported ${r.imported} terms from the sheet.`; setTimeout(() => this.draw(), 600) } catch (e) { msg.textContent = (e as Error).message }
      } }, 'Import from Google Sheets')),
      msg,
    )
  }

  // --- live: mirror + controls ---------------------------------------------

  private async live() {
    const box = h('div')
    this.liveBox = box
    this.body.append(box)
    this.drawLive(this.ctl.store.state)
  }

  private drawLive(s: AppState) {
    const box = this.liveBox
    if (!box) return
    clear(box)
    const sess = s.session
    if (!sess) {
      box.append(h('p', { class: 'muted' }, 'Connecting to the session…'))
      return
    }
    const listening = isListening(s)
    const dot = sess.status === 'paused' ? 'paused' : listening || (sess.status === 'live' && sess.mode !== 'live_mic' && sess.mode !== 'typed') ? 'on' : ''
    const modeText = { live_mic: 'Live microphone', demo_script: 'Demo: scripted speech (no microphone)', demo_audio: 'Demo: recorded audio through real recognition', typed: 'Typed test input (no microphone)' }[sess.mode ?? 'live_mic']
    const stateText =
      s.conn === 'offline' || s.conn === 'connecting' ? 'Offline: reconnecting to the server…'
      : sess.status === 'paused' ? 'Paused: microphone off, nothing is processed'
      : sess.status === 'ended' || sess.status === 'interrupted' ? 'Session ended'
      : sess.status === 'ready' ? 'Ready: not listening'
      : sess.mode === 'live_mic' ? (listening ? 'Listening' : s.micError || s.sttMessage || 'Microphone on, waiting for audio')
      : sess.mode === 'typed' ? 'Not listening: type a phrase below'
      : 'Playing demo'
    box.append(
      h('div', { class: 'card' },
        h('div', { class: 'live-status' }, h('span', { class: `dot ${dot}` }), h('b', {}, stateText)),
        h('p', { class: 'small muted' }, `${sess.name} · ${modeText}`),
        s.statusMessage ? h('p', { class: 'small muted' }, s.statusMessage) : null,
      ),
      h('div', { class: 'lens-wrap' }, this.preview.canvas,
        h('div', { class: 'lens-caption' }, s.hasBridge ? 'Mirror of the lens (browser drawing of the same layout; the glasses or simulator are the reference).' : 'Lens preview: browser drawing of the exact layout the G2 renders. Not the hardware display.')),
    )
    if (sess.mode === 'demo_script' && s.lastDemoLine && sess.status === 'live') {
      box.append(h('p', { class: 'small muted' }, `Scripted line (${s.lastDemoLine.speaker}): “${s.lastDemoLine.text}”`))
    }
    const live = sess.status === 'live' || sess.status === 'paused'
    if (live) {
      box.append(h('div', { class: 'row', style: 'margin:12px 0' },
        sess.status === 'paused'
          ? h('button', { class: 'btn primary', onclick: () => this.ctl.resume('phone') }, 'Resume')
          : h('button', { class: 'btn', onclick: () => this.ctl.pause('phone') }, 'Pause'),
        h('button', { class: 'btn', onclick: () => this.ctl.command('save', 'phone') }, 'Save current term'),
        h('button', { class: 'btn', onclick: () => this.ctl.command('define', 'phone') }, 'Define'),
        h('button', { class: 'btn danger', onclick: () => this.ctl.end() }, 'End session'),
      ))
      if (sess.mode === 'typed' && sess.status === 'live') {
        const input = h('input', { type: 'text', placeholder: 'Type what a speaker says, e.g. "She was prescribed apixaban"' })
        const send = () => { if (input.value.trim()) { this.ctl.typed(input.value); input.value = '' } }
        input.addEventListener('keydown', e => { if ((e as KeyboardEvent).key === 'Enter') send() })
        box.append(h('div', { class: 'row' }, h('div', { class: 'grow' }, input), h('button', { class: 'btn', onclick: send }, 'Send')),
          h('p', { class: 'small muted' }, 'Commands work too: "Court Cue, save this term", "Court Cue, define last term".'))
      }
    } else if (sess.status === 'ended' || sess.status === 'interrupted') {
      box.append(h('div', { class: 'row', style: 'margin:12px 0' }, h('button', { class: 'btn primary', onclick: () => this.go('review') }, 'Review session')))
    } else {
      box.append(h('div', { class: 'card' }, this.startControls(sess)))
    }
    if (s.cues.length) {
      box.append(h('h2', {}, 'Terms so far'), h('div', { class: 'card' }, ...s.cues.slice(-8).reverse().map(c =>
        h('div', { class: 'cue-row' }, h('span', {}, h('b', {}, c.term), ' ', h('span', { class: 'muted small' }, c.definition)), h('span', { class: `badge ${c.kind === 'ai' ? 'ai' : c.kind === 'glossary' || c.kind === 'reusable' ? 'v' : ''}` }, `${c.label}${c.saved ? ' ★' : ''}`)),
      )))
    }
  }

  private onState(s: AppState) {
    if (this.screen === 'live') this.drawLive(s)
    if (s.summary && this.screen === 'live' && s.session && (s.session.status === 'ended' || s.session.status === 'interrupted')) {
      // stay; the "Review session" button is shown
    }
  }

  // --- review ----------------------------------------------------------------

  private async review() {
    const [sum, unknown] = await Promise.all([
      get<Summary>(`/api/sessions/${this.sessionId}/summary`),
      get<Unknown[]>(`/api/review/unknown?session_id=${this.sessionId}`),
    ])
    const c = sum.counts
    const stat = (n: number | string, label: string) => h('div', { class: 'stat' }, h('b', {}, String(n)), h('span', {}, label))
    this.body.append(
      h('h2', {}, `Review · ${sum.name}`),
      sum.status === 'live' || sum.status === 'paused' ? h('p', { class: 'notice' }, 'This session is still running. End it from the Live screen or the glasses for final numbers.') : h('span'),
      h('div', { class: 'stats' },
        stat(c.terms_detected, 'terms shown'), stat(c.glossary_matches, 'glossary matches'), stat(c.unknown_terms, 'unknown terms'),
        stat(c.saved, 'saved for review'), stat(c.low_confidence, 'low confidence'), stat(c.repeats_suppressed, 'repeats suppressed'),
        stat(fmtDuration(sum.duration_s), 'active listening time'),
      ),
      h('h2', {}, `Unknown & saved terms to verify (${unknown.length})`),
      ...(unknown.length ? unknown.map(u => this.unknownCard(u)) : [h('p', { class: 'muted' }, 'Nothing to verify.')]),
      this.itemList('Saved during the session', sum.saved),
      this.itemList('Low confidence (check these)', sum.low_confidence),
      this.itemList('Everything shown on the lens', sum.detected),
      h('h2', {}, 'Data'),
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, 'Stored for this session: detected terms (term, what was heard, time, confidence), unknown-term snippets of a few words, and session events. No audio. No transcript.'),
        h('button', { class: 'btn danger', onclick: async () => {
          if (!confirm('Permanently delete this session and everything recorded for it?')) return
          await del(`/api/sessions/${this.sessionId}`)
          this.ctl.closeSession()
          this.sessionId = null
          this.go('home')
        } }, 'Delete this session’s data'),
      ),
    )
  }

  private itemList(title: string, items: SummaryItem[]): HTMLElement {
    if (!items.length) return h('span')
    return h('div', {}, h('h2', {}, `${title} (${items.length})`), h('div', { class: 'card' }, ...items.map(i =>
      h('div', { class: 'cue-row' },
        h('span', {}, h('b', {}, i.term), i.heard.toLowerCase() !== i.term.toLowerCase() ? h('span', { class: 'muted small' }, ` heard “${i.heard}”`) : null, h('div', { class: 'small muted' }, i.definition)),
        h('span', { class: 'small muted', style: 'text-align:right' }, `${fmtOffset(i.offset_s)} · ${i.label || i.match_type}`, h('br'), `conf ${Math.round(i.confidence * 100)}%${i.displayed ? '' : ' · hidden'}${i.input !== 'speech' ? ` · ${i.input}` : ''}`),
      ),
    )))
  }

  private unknownCard(u: Unknown): HTMLElement {
    const def = h('input', { type: 'text', value: u.verified_definition, placeholder: u.ai_definition ? `AI draft: ${u.ai_definition}` : 'Verified definition (≈ 5–8 words)' })
    const eq = h('input', { type: 'text', value: u.verified_equivalent, dir: 'auto', placeholder: u.ai_equivalent ? `AI draft: ${u.ai_equivalent}` : 'Target-language equivalent' })
    const pron = h('input', { type: 'text', value: u.verified_pronunciation, placeholder: u.ai_pronunciation || 'Pronunciation' })
    // Prefill the spelling Claude identified; the recogniser may have misheard it.
    const term = h('input', { type: 'text', value: u.ai_term || u.surface, placeholder: 'Term as it should be written' })
    const msg = h('p', { class: 'small' })
    const done = u.status === 'added'
    return h('div', { class: 'card unknown-item' },
      h('div', { class: 'row' }, h('h3', { class: 'grow' }, u.surface), u.saved_by_user ? h('span', { class: 'badge' }, 'saved by you') : null, h('span', { class: `badge ${done ? 'v' : ''}` }, u.status)),
      h('p', { class: 'small muted' }, `${u.guessed_category || 'term'} · ${u.reason}`),
      u.snippet ? h('p', { class: 'small' }, `“…${u.snippet}…”`) : null,
      u.ai_definition ? h('p', { class: 'small' }, h('span', { class: 'badge ai' }, 'AI · unverified'), ` ${u.ai_definition}${u.ai_equivalent ? ` · ${u.ai_equivalent}` : ''}`) : null,
      done ? h('p', { class: 'small muted' }, 'Added to your glossary.') : h('div', { class: 'unknown-item' },
        h('label', { class: 'field' }, u.ai_term && u.ai_term.toLowerCase() !== u.surface.toLowerCase() ? `Term (heard “${u.surface}”, AI suggests “${u.ai_term}”)` : 'Term', term),
        h('div', { class: 'grid2' }, def, eq), pron, msg,
        h('div', { class: 'row' },
          h('button', { class: 'btn primary', onclick: async () => {
            try {
              await patch(`/api/unknown/${u.id}`, { verified_definition: def.value, verified_equivalent: eq.value, verified_pronunciation: pron.value })
              const r = await post<{ verification: string }>(`/api/unknown/${u.id}/add-to-glossary`, { term: term.value.trim() || u.surface })
              msg.textContent = r.verification === 'verified' ? 'Added to “My verified terms”.' : 'Added as “needs review” (AI draft, not verified by you).'
              setTimeout(() => this.draw(), 900)
            } catch (e) { msg.textContent = e instanceof ApiError ? e.message : String(e) }
          } }, 'Add to my glossary'),
          h('button', { class: 'btn', onclick: async () => { await del(`/api/unknown/${u.id}`); this.draw() } }, 'Dismiss'),
        ),
      ),
    )
  }

  // --- settings & privacy -----------------------------------------------------

  private async settings() {
    const url = h('input', { type: 'url', value: apiBase() })
    let policy: Record<string, unknown> | null = null
    try { policy = await get('/api/privacy') } catch { /* shown as unreachable above */ }
    this.body.append(
      h('h2', {}, 'Server'),
      h('div', { class: 'card' },
        h('label', { class: 'field' }, 'COURTCUE server URL', url),
        h('div', { class: 'row', style: 'margin-top:8px' }, h('button', { class: 'btn', onclick: async () => { setApiBase(url.value); await this.loadHealth(); this.draw() } }, 'Save & reconnect')),
      ),
      h('h2', {}, 'Data retention'),
      h('div', { class: 'card' }, ...(policy ? policyView(policy) : [h('p', { class: 'muted' }, 'Policy unavailable while the server is unreachable.')])),
      h('h2', {}, 'Delete'),
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, 'Removes every session, detected term, unknown term and event. Glossaries are kept.'),
        h('button', { class: 'btn danger', onclick: async () => {
          if (!confirm('Permanently delete ALL session data? Glossaries are kept.')) return
          await del('/api/data/sessions')
          this.ctl.closeSession()
          this.sessionId = null
          this.go('home')
        } }, 'Delete all session data'),
      ),
    )
  }
}

function policyView(p: Record<string, unknown>): HTMLElement[] {
  const out: HTMLElement[] = []
  for (const [k, v] of Object.entries(p)) {
    const title = k.replace(/_/g, ' ')
    if (Array.isArray(v)) out.push(h('p', {}, h('b', {}, `${title}: `)), h('ul', { class: 'small' }, ...v.map(x => h('li', {}, String(x)))))
    else out.push(h('p', { class: 'small' }, h('b', {}, `${title}: `), String(v)))
  }
  return out
}
