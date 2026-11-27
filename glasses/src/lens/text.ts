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

/** Fit to at most `maxLines` lines of `maxPx`, truncating the last line. */
export function fitLines(text: string, maxPx: number, maxLines: number): string {
  const clean = sanitize(text).trim()
  if (!clean) return ''
  if (measureTextWrap(clean, maxPx).lineCount <= maxLines) return clean
  // Greedy word fill, then truncate whatever is left onto the final line.
  const words = clean.split(/\s+/)
  const lines: string[] = []
  let cur = ''
  for (let i = 0; i < words.length; i++) {
    const next = cur ? `${cur} ${words[i]}` : words[i]
    if (measureTextWrap(next, maxPx).lineCount === 1) {
      cur = next
      continue
    }
    lines.push(cur)
    cur = words[i]
    if (lines.length === maxLines - 1) {
      lines.push(pxTruncate(words.slice(i).join(' '), maxPx))
      return lines.join('\n')
    }
  }
  lines.push(cur)
  return lines.slice(0, maxLines).join('\n')
}

/** Lay out "left … right" on one line by padding with spaces (proportional font). */
export function spread(left: string, right: string, maxPx: number): string {
  const l = sanitize(left)
  const r = sanitize(right)
  const space = Math.max(1, getTextWidth(' '))
  const gaps = Math.max(1, Math.floor((maxPx - getTextWidth(l) - getTextWidth(r)) / space))
  return `${l}${' '.repeat(gaps)}${r}`
}
