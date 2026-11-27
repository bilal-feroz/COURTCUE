// Browser approximation of the lens, drawn from the same LensPage spec the
// glasses render. Used by the phone/desktop companion. It is labelled as an
// approximation in the UI: the simulator and real glasses are the reference.

import type { LensPage } from './model'
import { renderTile } from './script'

const GREEN = [60, 250, 68]
const LEVELS = [0.18, 0.4, 0.62, 0.82, 1]

export class LensPreview {
  readonly canvas: HTMLCanvasElement
  private ctx: CanvasRenderingContext2D
  private gen = 0

  constructor() {
    this.canvas = document.createElement('canvas')
    this.canvas.width = 576
    this.canvas.height = 288
    this.canvas.className = 'lens-canvas'
    this.ctx = this.canvas.getContext('2d')!
  }

  async draw(page: LensPage, listIndex = 0): Promise<void> {
    const gen = ++this.gen
    const ctx = this.ctx
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, 576, 288)
    ctx.textBaseline = 'top'
    ctx.font = '19px "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
    for (const b of page.boxes) {
      if (b.kind === 'text') {
        if (b.border?.width) {
          ctx.strokeStyle = color(Math.min(4, Math.round(b.border.color / 4)))
          ctx.lineWidth = b.border.width
          roundRect(ctx, b.x + 0.5, b.y + 0.5, b.w - 1, b.h - 1, b.border.radius)
          ctx.stroke()
        }
        ctx.fillStyle = color(b.bright)
        const pad = b.pad ?? 0
        b.content.split('\n').forEach((line, i) => {
          const y = b.y + pad + i * 27
          if (y + 22 <= b.y + b.h) ctx.fillText(line, b.x + pad, y + 3, b.w - pad * 2)
        })
      } else if (b.kind === 'list') {
        b.items.forEach((item, i) => {
          const y = b.y + 4 + i * 40
          if (y + 34 > b.y + b.h) return
          if (i === listIndex) {
            ctx.strokeStyle = color(4)
            roundRect(ctx, b.x + 0.5, y + 0.5, b.w - 1, 34, 6)
            ctx.stroke()
          }
          ctx.fillStyle = color(i === listIndex ? 4 : 2)
          ctx.fillText(item, b.x + 12, y + 7, b.w - 24)
        })
      } else if (b.kind === 'image' && b.tile) {
        const bytes = await renderTile(b.tile.text, b.tile.opts)
        if (gen !== this.gen) return
        const bmp = await createImageBitmap(new Blob([bytes as BlobPart], { type: 'image/png' }))
        if (gen !== this.gen) return
        // Tint white → green like the micro-LED panel.
        ctx.save()
        ctx.drawImage(bmp, b.x, b.y, b.w, b.h)
        ctx.globalCompositeOperation = 'multiply'
        ctx.fillStyle = `rgb(${GREEN.join(',')})`
        ctx.fillRect(b.x, b.y, b.w, b.h)
        ctx.restore()
      }
    }
  }
}

function color(level: number): string {
  const k = LEVELS[Math.max(0, Math.min(4, level))]
  return `rgb(${GREEN.map(c => Math.round(c * k)).join(',')})`
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}
