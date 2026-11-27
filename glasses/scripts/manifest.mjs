// Writes build/app.json for packing, with the network whitelist pointing at
// the backend you will actually use (the whitelist takes full origins only).
//
//   COURTCUE_API=https://courtcue.example.com npm run pack
//
// Both the http(s) and ws(s) origins are listed because the app uses REST and
// a WebSocket on the same host.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const manifest = JSON.parse(readFileSync(join(root, 'app.json'), 'utf8'))
const api = (process.env.COURTCUE_API || process.env.VITE_COURTCUE_API || 'http://localhost:8787').replace(/\/$/, '')
const url = new URL(api)
const ws = `${url.protocol === 'https:' ? 'wss:' : 'ws:'}//${url.host}`
const origins = [`${url.protocol}//${url.host}`, ws]

for (const p of manifest.permissions) {
  if (p.name === 'network') p.whitelist = origins
}
mkdirSync(join(root, 'build'), { recursive: true })
writeFileSync(join(root, 'build', 'app.json'), JSON.stringify(manifest, null, 2) + '\n')
console.log(`build/app.json → network whitelist ${origins.join(', ')}`)
