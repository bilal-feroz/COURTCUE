// Normalise G2 / R1 input into a small set of gestures.
//
// Pitfalls handled here (from the SDK docs and other teams' notes):
// * CLICK_EVENT is 0 and protobuf drops zero values, so a tap arrives with
//   eventType undefined. Resolve the default *inside* each envelope, or every
//   audio frame would look like a tap.
// * Long press always arrives on sysEvent with no eventSource.
// * A tap followed by a hold is the OS's contextual-menu gesture; drop a long
//   press that starts right after a tap.
// * The same gesture can arrive twice (sys + text/list envelope); dedupe.
// * Opening the OS menu emits FOREGROUND_ENTER/EXIT: that is not "app closed".

import { EventSourceType, OsEventTypeList, type EvenHubEvent } from '@evenrealities/even_hub_sdk'

export type Gesture =
  | { kind: 'tap'; source: string }
  | { kind: 'double'; source: string }
  | { kind: 'up'; source: string }
  | { kind: 'down'; source: string }
  | { kind: 'hold'; source: string }
  | { kind: 'select'; index: number; source: string }
  | { kind: 'menu'; itemId: number }
  | { kind: 'exit' }

function typeOf(env?: { eventType?: OsEventTypeList }): OsEventTypeList | null {
  if (!env) return null
  return env.eventType ?? OsEventTypeList.CLICK_EVENT
}

function sourceName(src?: EventSourceType): string {
  switch (src) {
    case EventSourceType.TOUCH_EVENT_FROM_RING: return 'ring'
    case EventSourceType.TOUCH_EVENT_FROM_GLASSES_L: return 'left'
    case EventSourceType.TOUCH_EVENT_FROM_GLASSES_R: return 'right'
    default: return 'glasses'
  }
}

export class InputNormaliser {
  private last = new Map<string, number>()
  private lastTapAt = 0

  constructor(private onGesture: (g: Gesture) => void) {}

  handle(event: EvenHubEvent): void {
    if (event.menuItemClickEvent?.itemID !== undefined) {
      this.emit({ kind: 'menu', itemId: event.menuItemClickEvent.itemID })
      return
    }
    if (event.audioEvent) return

    const sys = event.sysEvent
    const sysType = typeOf(sys)
    const source = sourceName(sys?.eventSource)

    if (sysType === OsEventTypeList.SYSTEM_EXIT_EVENT || sysType === OsEventTypeList.ABNORMAL_EXIT_EVENT) {
      this.emit({ kind: 'exit' })
      return
    }
    if (sysType === OsEventTypeList.FOREGROUND_ENTER_EVENT || sysType === OsEventTypeList.FOREGROUND_EXIT_EVENT) return
    if (sysType === OsEventTypeList.IMU_DATA_REPORT) return
    if (sysType === OsEventTypeList.LONG_PRESS_RELEASE_EVENT) return
    if (sysType === OsEventTypeList.LONG_PRESS_EVENT) {
      if (Date.now() - this.lastTapAt < 600) return // the OS menu gesture
      this.emit({ kind: 'hold', source })
      return
    }

    const list = event.listEvent
    const listType = typeOf(list)
    if (list && (listType === OsEventTypeList.CLICK_EVENT)) {
      // Index 0 is also dropped on the wire.
      this.emit({ kind: 'select', index: list.currentSelectItemIndex ?? 0, source })
      return
    }

    const t = typeOf(event.textEvent) ?? listType ?? sysType
    switch (t) {
      case OsEventTypeList.DOUBLE_CLICK_EVENT:
        this.emit({ kind: 'double', source })
        break
      case OsEventTypeList.CLICK_EVENT:
        this.lastTapAt = Date.now()
        this.emit({ kind: 'tap', source })
        break
      case OsEventTypeList.SCROLL_TOP_EVENT:
        this.emit({ kind: 'up', source })
        break
      case OsEventTypeList.SCROLL_BOTTOM_EVENT:
        this.emit({ kind: 'down', source })
        break
    }
  }

  private emit(g: Gesture): void {
    const key = g.kind
    const now = Date.now()
    const window = g.kind === 'select' || g.kind === 'tap' ? 350 : 150
    if (now - (this.last.get(key) ?? 0) < window) return
    this.last.set(key, now)
    this.onGesture(g)
  }
}
