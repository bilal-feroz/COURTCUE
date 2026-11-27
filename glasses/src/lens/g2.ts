// Renders LensPage specs to the G2 through the Even Hub SDK.
//
// * Structure changes (page switch, list items, menu) → rebuildPageContainer.
//   The very first page uses createStartUpPageContainer; if the WebView was
//   reloaded the host already has a page, so we fall back to a rebuild.
// * Text changes → textContainerUpgrade (flicker-free on hardware).
// * Image changes → updateImageRawData, strictly one at a time.
// * Every bridge call is serialised and has a timeout, so a flaky Bluetooth
//   hop can't wedge the render loop.

import {
  CreateStartUpPageContainer,
  ImageContainerProperty,
  ImageRawDataUpdate,
  ImageRawDataUpdateResult,
  ListContainerProperty,
  ListItemContainerProperty,
  MenuContainerProperty,
  MenuItemProperty,
  RebuildPageContainer,
  StartUpPageCreateResult,
  TextContainerProperty,
  TextContainerUpgrade,
  type EvenAppBridge,
} from '@evenrealities/even_hub_sdk'
import type { Box, ImageBox, LensPage, TextBox } from './model'
import { blankTile, renderTile } from './script'

const CALL_TIMEOUT_MS = 6000

function withTimeout<T>(p: Promise<T>, label: string): Promise<T> {
  return Promise.race([
    p,
    new Promise<T>((_, reject) => setTimeout(() => reject(new Error(`${label} timed out`)), CALL_TIMEOUT_MS)),
  ])
}

function structure(page: LensPage): string {
  return JSON.stringify([
    page.key,
    page.menu,
    page.boxes.map(b => [b.kind, b.name, b.x, b.y, b.w, b.h, b.kind === 'list' ? b.items : b.kind === 'text' ? [b.border, b.capture] : 0]),
  ])
}

function tileKey(b: ImageBox): string {
  return b.tile ? JSON.stringify(b.tile) : 'blank'
}

export class G2Lens {
  private created = false
  private sig = ''
  private texts = new Map<string, { content: string; bright: number }>()
  private images = new Map<string, string>()
  private chain: Promise<void> = Promise.resolve()
  private pending: LensPage | null = null
  private running = false
  /** Milliseconds the last image send took; the UI can show "slow link". */
  lastImageMs = 0
  onError: (msg: string) => void = () => {}

  constructor(private bridge: EvenAppBridge) {}

  /** Latest page wins: intermediate states are skipped if the link is slow. */
  render(page: LensPage): void {
    this.pending = page
    if (this.running) return
    this.running = true
    this.chain = this.chain.then(async () => {
      while (this.pending) {
        const next = this.pending
        this.pending = null
        try {
          await this.apply(next)
        } catch (e) {
          console.error('[lens]', e)
          this.onError((e as Error).message)
        }
      }
      this.running = false
    })
  }

  private async apply(page: LensPage): Promise<void> {
    const sig = structure(page)
    if (!this.created || sig !== this.sig) {
      await this.rebuild(page)
      this.sig = sig
    } else {
      for (const b of page.boxes) {
        if (b.kind !== 'text') continue
        const prev = this.texts.get(b.name)
        const content = b.content || ' '
        if (prev && prev.content === content && prev.bright === b.bright) continue
        await withTimeout(
          this.bridge.textContainerUpgrade(
            new TextContainerUpgrade({ containerID: b.id, containerName: b.name, content, textColor: b.bright }),
          ),
          'textContainerUpgrade',
        )
        this.texts.set(b.name, { content, bright: b.bright })
      }
    }
    for (const b of page.boxes) {
      if (b.kind === 'image') await this.pushImage(b)
    }
  }

  private async rebuild(page: LensPage): Promise<void> {
    const payload = {
      containerTotalNum: page.boxes.length,
      textObject: page.boxes.filter((b): b is TextBox => b.kind === 'text').map(toText),
      imageObject: page.boxes.filter((b): b is ImageBox => b.kind === 'image').map(toImage),
      listObject: page.boxes.filter(b => b.kind === 'list').map(toList),
      ...(page.menu ? { menuObject: new MenuContainerProperty({ menuItems: page.menu.map(m => new MenuItemProperty(m)) }) } : {}),
    }
    if (!this.created) {
      const res = await withTimeout(
        this.bridge.createStartUpPageContainer(new CreateStartUpPageContainer(payload)),
        'createStartUpPageContainer',
      )
      if (res !== StartUpPageCreateResult.success) {
        // After a WebView reload the host still holds our page: rebuild it.
        const ok = await withTimeout(this.bridge.rebuildPageContainer(new RebuildPageContainer(payload)), 'rebuildPageContainer')
        if (!ok) throw new Error(`Could not create the glasses page (code ${res})`)
      }
      this.created = true
    } else {
      const ok = await withTimeout(this.bridge.rebuildPageContainer(new RebuildPageContainer(payload)), 'rebuildPageContainer')
      if (!ok) throw new Error('rebuildPageContainer rejected the page')
    }
    this.texts.clear()
    this.images.clear()
    for (const b of page.boxes) {
      if (b.kind === 'text') this.texts.set(b.name, { content: b.content || ' ', bright: b.bright })
      // A fresh image container is empty, which is what a null tile means.
      if (b.kind === 'image' && !b.tile) this.images.set(b.name, 'blank')
    }
  }

  private async pushImage(b: ImageBox): Promise<void> {
    const key = tileKey(b)
    if (this.images.get(b.name) === key) return
    const bytes = b.tile ? await renderTile(b.tile.text, b.tile.opts) : await blankTile(b.w, b.h)
    const t0 = performance.now()
    const res = await withTimeout(
      this.bridge.updateImageRawData(new ImageRawDataUpdate({ containerID: b.id, containerName: b.name, imageData: bytes })),
      'updateImageRawData',
    )
    this.lastImageMs = performance.now() - t0
    if (res !== ImageRawDataUpdateResult.success) {
      this.onError(`Image update failed: ${res}`)
      return
    }
    this.images.set(b.name, key)
  }

  /** Exit through the system confirmation dialog (required on the root page). */
  exit(): Promise<boolean> {
    return this.bridge.shutDownPageContainer(1)
  }
}

function toText(b: TextBox): TextContainerProperty {
  return new TextContainerProperty({
    xPosition: b.x, yPosition: b.y, width: b.w, height: b.h,
    borderWidth: b.border?.width ?? 0, borderColor: b.border?.color ?? 0, borderRadius: b.border?.radius ?? 0,
    paddingLength: b.pad ?? 0, containerID: b.id, containerName: b.name, content: b.content || ' ',
    isEventCapture: b.capture ? 1 : 0, zOrderIndex: b.z, textColor: b.bright,
  })
}

function toImage(b: ImageBox): ImageContainerProperty {
  return new ImageContainerProperty({
    xPosition: b.x, yPosition: b.y, width: b.w, height: b.h, containerID: b.id, containerName: b.name, zOrderIndex: b.z,
  })
}

function toList(b: Box): ListContainerProperty {
  if (b.kind !== 'list') throw new Error('not a list')
  return new ListContainerProperty({
    xPosition: b.x, yPosition: b.y, width: b.w, height: b.h, containerID: b.id, containerName: b.name,
    borderWidth: 0, borderColor: 0, paddingLength: 2, isEventCapture: 1, zOrderIndex: b.z,
    itemContainer: new ListItemContainerProperty({ itemCount: b.items.length, itemName: b.items.map(i => i.slice(0, 60)), isItemSelectBorderEn: 1 }),
  })
}
