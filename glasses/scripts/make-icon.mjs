// Generates the 24×24 Even Hub store icon (glasses/icon.png) under the
// portal's rules: only transparent or opaque #F4F4F4 pixels, lit pixels in
// raster-aligned 2×2 blocks. Drawn on a 12×12 grid: a "C" with a cue dot.
import { writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { deflateSync } from 'node:zlib'

const GRID = [
  '............',
  '...XXXXX....',
  '..XX...XX...',
  '.XX.........',
  '.XX.........',
  '.XX.........',
  '.XX.........',
  '..XX...XX...',
  '...XXXXX....',
  '............',
  '.........XX.',
  '.........XX.',
]

const size = 24
const rows = []
for (let y = 0; y < size; y++) {
  const row = Buffer.alloc(1 + size * 4) // filter byte 0 + RGBA
  for (let x = 0; x < size; x++) {
    if (GRID[y >> 1][x >> 1] === 'X') row.set([0xf4, 0xf4, 0xf4, 0xff], 1 + x * 4)
  }
  rows.push(row)
}

const crcTable = Array.from({ length: 256 }, (_, n) => {
  let c = n
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
  return c >>> 0
})
const crc32 = buf => {
  let c = 0xffffffff
  for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8)
  return (c ^ 0xffffffff) >>> 0
}
const chunk = (type, data) => {
  const len = Buffer.alloc(4)
  len.writeUInt32BE(data.length)
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data])
  const crc = Buffer.alloc(4)
  crc.writeUInt32BE(crc32(body))
  return Buffer.concat([len, body, crc])
}
const ihdr = Buffer.alloc(13)
ihdr.writeUInt32BE(size, 0)
ihdr.writeUInt32BE(size, 4)
ihdr.set([8, 6, 0, 0, 0], 8) // 8-bit RGBA
const png = Buffer.concat([
  Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
  chunk('IHDR', ihdr),
  chunk('IDAT', deflateSync(Buffer.concat(rows))),
  chunk('IEND', Buffer.alloc(0)),
])
const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'icon.png')
writeFileSync(out, png)
console.log(`wrote ${out} (${png.length} bytes)`)
