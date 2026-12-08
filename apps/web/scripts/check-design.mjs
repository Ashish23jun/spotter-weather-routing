// Fails the lint step when a stylesheet steps outside the design scale (design doc §12.6):
// every text size is a --text-* token, the 11px tick size only on the timeline, and only the
// four loaded Inter weights. Token values themselves live in src/styles/global.css.
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'

const root = new URL('../src/', import.meta.url).pathname
const TICK_ALLOWED = new Set(['features/playback/playback.css'])
const WEIGHTS = new Set(['400', '500', '600', '700', 'inherit'])

function cssFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return cssFiles(path)
    return entry.name.endsWith('.css') ? [path] : []
  })
}

const problems = []
for (const file of cssFiles(root)) {
  const name = relative(root, file)
  readFileSync(file, 'utf8')
    .split('\n')
    .forEach((line, i) => {
      const at = `${name}:${i + 1}`
      const decl = line.trim()
      if (decl.startsWith('--')) return // a token definition
      const size = /^font-size:\s*([^;]+);/.exec(decl)?.[1]
      if (size && size !== 'inherit' && !/^var\(--text-[a-z-]+\)$/.test(size))
        problems.push(`${at} font-size "${size}" is not a --text-* token`)
      const font = /^font:\s*([^;]+);/.exec(decl)?.[1]
      if (font && font !== 'inherit' && !/var\(--text-[a-z-]+\)/.test(font))
        problems.push(`${at} font shorthand "${font}" has no --text-* size`)
      if (/--text-tick/.test(decl) && !decl.startsWith('--') && !TICK_ALLOWED.has(name))
        problems.push(`${at} the 11px tick size is only for the timeline`)
      const weight = /^font-weight:\s*([^;]+);/.exec(decl)?.[1]
      if (weight && !WEIGHTS.has(weight)) problems.push(`${at} font-weight ${weight} is not loaded`)
    })
}

if (problems.length) {
  console.error(`Design scale check failed:\n  ${problems.join('\n  ')}`)
  process.exit(1)
}
console.log('Design scale check passed.')
