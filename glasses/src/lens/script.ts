// Draw text the firmware font can't (Arabic, Urdu, Hindi …) into an image
// tile. The browser's text engine does the shaping and right-to-left layout,
// with a bundled Noto Sans Arabic so the result is the same on every phone.
// The SDK takes encoded PNG bytes and converts them to 4-bit greyscale.

import arabicRegular from '@fontsource/noto-sans-arabic/files/noto-sans-arabic-arabic-400-normal.woff2?url'
import arabicBold from '@fontsource/noto-sans-arabic/files/noto-sans-arabic-arabic-700-normal.woff2?url'

const FAMILY = 'CourtCueArabic'
let fontsReady: Promise<void> | null = null

export function loadScriptFonts(): Promise<void> {
  if (!fontsReady) {
    const faces = [
      new FontFace(FAMILY, `url(${arabicRegular})`, { weight: '400' }),
      new FontFace(FAMILY, `url(${arabicBold})`, { weight: '700' }),
    ]
    fontsReady = Promise.all(
      faces.map(f => f.load().then(loaded => { document.fonts.add(loaded) }).catch(() => undefined)),
    ).then(() => undefined)
  }
  return fontsReady
}

const RTL = /[֐-ࣿיִ-﷿ﹰ-﻿]/

export interface TileOptions {
  width: number // ≤ 288 (SDK image container limit)
  height: number // ≤ 144
  maxFont: number
  minFont: number
  align: 'right' | 'center' | 'left'
  bold?: boolean
}

const cache = new Map<string, Uint8Array>()

/** Render `text` to PNG bytes sized for an image container. White = brightest green. */
export async function renderTile(text: string, opts: TileOptions): Promise<Uint8Array> {
  const key = JSON.stringify([text, opts])
  const hit = cache.get(key)
  if (hit) return hit
  await loadScriptFonts()
  const canvas = document.createElement('canvas')
  canvas.width = opts.width
  canvas.height = opts.height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('2d canvas unavailable')
  ctx.fillStyle = '#000'
  ctx.fillRect(0, 0, opts.width, opts.height)
  if (text.trim()) {
    const rtl = RTL.test(text)
    ctx.direction = rtl ? 'rtl' : 'ltr'
    ctx.fillStyle = '#fff'
    ctx.textBaseline = 'middle'
    const pad = 6
    const maxW = opts.width - pad * 2
    const lines = layout(ctx, text, opts, maxW)
    const size = lines.size
    ctx.font = font(size, opts.bold)
    ctx.textAlign = opts.align
    const x = opts.align === 'right' ? opts.width - pad : opts.align === 'center' ? opts.width / 2 : pad
    const lineH = size * 1.35
    const top = (opts.height - lineH * lines.lines.length) / 2 + lineH / 2
    lines.lines.forEach((ln, i) => ctx.fillText(ln, x, top + i * lineH))
  }
  const blob: Blob = await new Promise((resolve, reject) =>
    canvas.toBlob(b => (b ? resolve(b) : reject(new Error('toBlob failed'))), 'image/png'),
  )
  const bytes = new Uint8Array(await blob.arrayBuffer())
  cache.set(key, bytes)
  if (cache.size > 64) cache.delete(cache.keys().next().value!)
  return bytes
}

function font(size: number, bold?: boolean) {
  return `${bold ? 700 : 400} ${size}px ${FAMILY}, "Noto Sans Arabic", "Segoe UI", "Geeza Pro", sans-serif`
}

/** Largest font size (down to minFont) that fits in one line, else two lines. */
function layout(ctx: CanvasRenderingContext2D, text: string, opts: TileOptions, maxW: number) {
  const fits = (lines: string[], size: number) => {
    ctx.font = font(size, opts.bold)
    return lines.every(l => ctx.measureText(l).width <= maxW) && lines.length * size * 1.35 <= opts.height
  }
  for (let size = opts.maxFont; size >= opts.minFont; size -= 2) {
    if (fits([text], size)) return { size, lines: [text] }
  }
  const words = text.split(/\s+/)
  for (let size = opts.maxFont; size >= opts.minFont; size -= 2) {
    for (let cut = Math.ceil(words.length / 2); cut < words.length; cut++) {
      const lines = [words.slice(0, cut).join(' '), words.slice(cut).join(' ')]
      if (fits(lines, size)) return { size, lines }
    }
  }
  return { size: opts.minFont, lines: [text] }
}

/** A blank tile, used to clear an image container. */
export function blankTile(width: number, height: number): Promise<Uint8Array> {
  return renderTile('', { width, height, maxFont: 10, minFont: 10, align: 'right' })
}
