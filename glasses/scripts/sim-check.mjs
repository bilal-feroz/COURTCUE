// Drive and record the Even Hub simulator through its automation API.
//
//   npx evenhub-simulator "http://127.0.0.1:5191/?sample=medical&demo=script" --automation-port 9898
//   node scripts/sim-check.mjs --seconds 90 --out sim-frames [--input "tap@20,up@30,double@40"]
//
// Saves every distinct glasses frame (576×288 PNG) with its timestamp, sends
// optional touchpad input at given seconds, and fails if the simulator logged
// missing glyphs ("glyph dsc. not found") or uncaught errors.
import { createHash } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, arr) => (a.startsWith('--') ? [...acc, [a.slice(2), arr[i + 1]]] : acc), []),
)
const base = `http://127.0.0.1:${args.port ?? 9898}`
const seconds = Number(args.seconds ?? 60)
const out = args.out ?? 'sim-frames'
const inputs = (args.input ?? '')
  .split(',')
  .filter(Boolean)
  .map(s => {
    const [action, at] = s.split('@')
    return { action, at: Number(at), done: false }
  })
mkdirSync(out, { recursive: true })

const ping = async () => {
  for (let i = 0; i < 30; i++) {
    try {
      if ((await (await fetch(`${base}/api/ping`)).text()).includes('pong')) return
    } catch {}
    await new Promise(r => setTimeout(r, 1000))
  }
  throw new Error('simulator automation API not reachable')
}

await ping()
await fetch(`${base}/api/console`, { method: 'DELETE' })
const t0 = Date.now()
let last = ''
let n = 0
while (Date.now() - t0 < seconds * 1000) {
  const t = (Date.now() - t0) / 1000
  for (const inp of inputs) {
    if (!inp.done && t >= inp.at) {
      inp.done = true
      await fetch(`${base}/api/input`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: inp.action }) })
      console.log(`${t.toFixed(1)}s  input ${inp.action}`)
    }
  }
  const png = Buffer.from(await (await fetch(`${base}/api/screenshot/glasses`)).arrayBuffer())
  const hash = createHash('sha1').update(png).digest('hex')
  if (hash !== last) {
    last = hash
    const name = `${String(n++).padStart(3, '0')}_${t.toFixed(1).padStart(5, '0')}s.png`
    writeFileSync(join(out, name), png)
    console.log(`${t.toFixed(1)}s  frame ${name}`)
  }
  await new Promise(r => setTimeout(r, 250))
}

const { entries } = await (await fetch(`${base}/api/console`)).json()
const bad = entries.filter(e => /glyph dsc\. not found|\[uncaught\]|\[unhandledrejection\]/i.test(e.message) || e.level === 'error')
writeFileSync(join(out, 'console.json'), JSON.stringify(entries, null, 2))
console.log(`\n${n} distinct frames in ${out}/; ${entries.length} console entries; ${bad.length} problems`)
for (const e of bad.slice(0, 20)) console.log(`  ${e.level}: ${e.message.slice(0, 200)}`)
process.exit(bad.length ? 1 : 0)
