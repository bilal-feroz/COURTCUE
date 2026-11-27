// COURTCUE entry point. The same bundle runs:
//   * inside the Even Realities app WebView (glasses lens + phone companion),
//   * in the Even Hub simulator (same, with the simulator's glasses),
//   * in a desktop browser (companion console + lens preview, no glasses).

import { waitForEvenAppBridge, type EvenAppBridge } from '@evenrealities/even_hub_sdk'
import './phone/styles.css'
import { apiBase } from './config'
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
  const restored = await Controller.restoreSessionId(bridge)
  const app = new Companion(ctl)
  await app.mount(restored)
  ;(window as unknown as { courtcue: unknown }).courtcue = { store, ctl }
}

void boot()
