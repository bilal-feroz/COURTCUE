// Fitting text to the G2 firmware font, using Even Realities' own metrics
// library (@evenrealities/pretext). The font has a fixed 27 px line height and
// covers Latin, Cyrillic/Greek and CJK. Anything else (Arabic, Hebrew,
// Devanagari, ✓, ⚠ …) has zero advance width: the firmware drops it silently.

import { getAdvW, getTextWidth, measureTextWrap, pxTruncate } from '@evenrealities/pretext'

export const LINE_HEIGHT = 27

/** True when every visible character exists in the firmware font. */
export function renderable(text: string): boolean {
  for (const ch of text) {
    if (ch === '\n' || ch === ' ') continue
    if (getAdvW(ch.codePointAt(0)!) === 0) return false
  }
  return true
}

/** Remove characters the firmware cannot draw (never leave holes or tofu). */
export function sanitize(text: string): string {
  let out = ''
  for (const ch of text) {
    if (ch === '\n' || ch === ' ' || getAdvW(ch.codePointAt(0)!) > 0) out += ch
  }
  return out.replace(/[ \t]+\n/g, '\n')
}

/** Truncate to one line of `maxPx`. */
export function oneLine(text: string, maxPx: number): string {
  return pxTruncate(sanitize(text).replace(/\s*\n\s*/g, ' '), maxPx)
}

/**
 * Fit to at most `maxLines` lines of `maxPx`, truncating the last line.
 * Explicit line breaks are kept: each paragraph starts on its own line.
 */
export function fitLines(text: string, maxPx: number, maxLines: number): string {
  const clean = sanitize(text).trim()
  if (!clean) return ''
  if (measureTextWrap(clean, maxPx).lineCount <= maxLines) return clean
  // Wrap each paragraph greedily, word by word, keeping the paragraph breaks.
  const lines: string[] = []
  for (const para of clean.split('\n')) {
    const words = para.trim().split(/\s+/).filter(Boolean)
    if (!words.length) {
      lines.push('')
      continue
    }
    let cur = ''
    for (const w of words) {
      const next = cur ? `${cur} ${w}` : w
      if (!cur || measureTextWrap(next, maxPx).lineCount === 1) cur = next
      else {
        lines.push(cur)
        cur = w
      }
    }
    lines.push(cur)
  }
  if (lines.length <= maxLines) return lines.join('\n')
  // Too long: keep the first lines and squeeze the rest into a truncated last line.
  const kept = lines.slice(0, maxLines - 1)
  kept.push(pxTruncate(lines.slice(maxLines - 1).join(' '), maxPx))
  return kept.join('\n')
}

/** Lay out "left … right" on one line by padding with spaces (proportional font). */
export function spread(left: string, right: string, maxPx: number): string {
  const l = sanitize(left)
  const r = sanitize(right)
  const space = Math.max(1, getTextWidth(' '))
  const gaps = Math.max(1, Math.floor((maxPx - getTextWidth(l) - getTextWidth(r)) / space))
  return `${l}${' '.repeat(gaps)}${r}`
}
