// COURTCUE entry point. The same bundle runs:
//   * inside the Even Realities app WebView (glasses lens + phone companion),
//   * in the Even Hub simulator (same, with the simulator's glasses),
//   * in a desktop browser (companion console + lens preview, no glasses).

import { waitForEvenAppBridge, type EvenAppBridge } from '@evenrealities/even_hub_sdk'
import './phone/styles.css'
import { post } from './api'
import { apiBase } from './config'
import type { Mode } from './types'
import { Controller } from './controller'
import { loadScriptFonts } from './lens/script'
import { Companion } from './phone/app'
import { initialState, Store } from './state'

async function detectBridge(): Promise<EvenAppBridge | null> {
  // The Even app (and the simulator) inject flutter_inappwebview; a plain
  // browser does not, and no glasses calls are attempted there.
  const host = (window as unknown as { flutter_inappwebview?: { callHandler?: unknown } }).flutter_inappwebview
  const timeout = new Promise<null>(resolve => setTimeout(() => resolve(null), 2500))
  const bridge = await Promise.race([waitForEvenAppBridge().catch(() => null), timeout])
  const present = Boolean((window as unknown as { flutter_inappwebview?: { callHandler?: unknown } }).flutter_inappwebview?.callHandler || host)
  return present ? bridge : null
}

async function boot() {
  void loadScriptFonts()
  const bridge = await detectBridge()
  const store = new Store(initialState(apiBase(), Boolean(bridge)))
  const ctl = new Controller(store, bridge)
  // Put something on the lens immediately: never a black screen.
  ctl.render()
  const params = new URLSearchParams(window.location.search)
  let sessionId = Number(params.get('session')) || (await Controller.restoreSessionId(bridge))
  // Repeatable demo links, e.g. ?sample=medical&demo=script. Only demo modes
  // can be started from a URL; the microphone always needs a deliberate tap.
  const sample = params.get('sample')
  if (sample && ['medical', 'legal', 'conference'].includes(sample)) {
    try {
      sessionId = (await post<{ id: number }>(`/api/sessions/quickstart/${sample}`)).id
    } catch (e) {
      console.error('quickstart failed', e)
    }
  }
  const app = new Companion(ctl)
  await app.mount(sessionId || null)
  const demo = DEMO_PARAMS[params.get('demo') ?? '']
  if (demo && sessionId && (await ctl.startWhenReady(demo))) app.go('live')
  ;(window as unknown as { courtcue: unknown }).courtcue = { store, ctl }
}

const DEMO_PARAMS: Record<string, Mode> = { script: 'demo_script', audio: 'demo_audio', typed: 'typed' }

void boot()
