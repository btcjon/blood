import fs from 'node:fs'
import path from 'node:path'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'

const [cli, cmd, ...args] = process.argv.slice(2)
const usage = `blood-rea-craft port scaffold SOURCE NEW_DIR
blood-rea-craft review batch DIR OUTPUT.json --deep
blood-rea-craft review sbom FILE_OR_DIR OUTPUT.json --deep
blood-rea-craft review finding STATE.json 1,2 "statement" [hypothesis|finding]
blood-rea-craft review html STATE.json OUTPUT.html
blood-rea-craft review record PAGE.html STEPS.json TRACE.json
blood-rea-craft review verify PAGE.html TRACE.json
Outputs must be new. Record and verify run trusted local fixtures in an isolated browser.`
const json = (obj) => JSON.stringify(obj, null, 2) + '\n'
const write = (file, value) =>
  fs.writeFileSync(file, typeof value === 'string' ? value : json(value), { flag: 'wx' })
function read(file) {
  const s = fs.lstatSync(file)
  if (!s.isFile() || s.size > 8 * 1024 * 1024) throw Error('Expected a regular file up to 8 MiB')
  return JSON.parse(fs.readFileSync(file, 'utf8'))
}
function inventory(input) {
  const root = path.resolve(input)
  const files = [],
    skipped = []
  let entries = 0,
    total = 0,
    truncated = false
  function walk(file, depth) {
    if (++entries > 1000 || files.length >= 120) {
      truncated = true
      return
    }
    const name = path.relative(root, file) || path.basename(file)
    try {
      const st = fs.lstatSync(file)
      if (st.isDirectory() && depth < 8) {
        for (const child of fs.readdirSync(file).sort()) {
          if (child.startsWith('.') || ['node_modules', 'vendor', 'target'].includes(child)) {
            skipped.push({ name: path.join(name, child), reason: 'excluded' })
            continue
          }
          walk(path.join(file, child), depth + 1)
          if (truncated) break
        }
      } else if (!st.isFile() || st.size > 16 * 1024 * 1024 || total + st.size > 128 * 1024 * 1024) {
        skipped.push({ name, reason: 'not regular, depth or size limit' })
      } else {
        total += st.size
        files.push({ file, name, size: st.size })
      }
    } catch (e) {
      skipped.push({ name, reason: e.code })
    }
  }
  walk(root, 0)
  return { files, skipped, truncated }
}
function batch(input, out) {
  const { files, skipped, truncated } = inventory(input)
  const results = []
  for (const { file, name, size } of files) {
    try {
      const text = execFileSync(cli, ['inspect', file, '--deep'], {
        encoding: 'utf8',
        timeout: 5000,
        stdio: ['ignore', 'pipe', 'pipe'],
      })
      const fields = Object.fromEntries(
        [...text.matchAll(/^(format|category|detail|limitation): (.*)$/gm)].map((m) => [m[1], m[2]]),
      )
      if (!fields.format) throw Error('No format returned')
      results.push({
        name,
        size,
        ...fields,
        sha256: createHash('sha256').update(fs.readFileSync(file)).digest('hex'),
      })
    } catch (e) {
      skipped.push({ name, reason: e.code || 'inspection failed' })
    }
  }
  write(out, { results, skipped, truncated })
  return { out, inspected: results.length, skipped: skipped.length, truncated }
}
function sbom(input, out) {
  const { files, skipped, truncated } = inventory(input)
  const components = new Map()
  function add(name, version, source) {
    if (!name || typeof name !== 'string') return
    const key = JSON.stringify([name, version])
    if (!components.has(key)) components.set(key, { type: 'library', name, version, properties: [] })
    const props = components.get(key).properties
    if (!props.some((p) => p.value === source)) props.push({ name: 'rea:source', value: source })
  }
  for (const { file, name } of files) {
    try {
      const base = path.basename(file)
      if (base === 'package-lock.json') {
        const lock = read(file)
        if (!lock.packages) throw Error('Expected npm lockfile v2 or v3')
        for (const [key, p] of Object.entries(lock.packages))
          if (key && !p.link) add(p.name || key.split('node_modules/').pop(), p.version, name)
      } else if (base === 'package.json') {
        const manifest = read(file)
        for (const section of [
          'dependencies',
          'devDependencies',
          'optionalDependencies',
          'peerDependencies',
        ])
          for (const [pkg, range] of Object.entries(manifest[section] || {}))
            add(pkg, undefined, name + ' ' + section + ' ' + range)
      } else {
        const header = Buffer.alloc(4)
        const fd = fs.openSync(file, 'r')
        try {
          fs.readSync(fd, header, 0, 4, 0)
        } finally {
          fs.closeSync(fd)
        }
        if (
          !['cffaedfe', 'cefaedfe', 'cafebabe', 'cafebabf', 'feedfacf'].includes(header.toString('hex'))
        ) {
          skipped.push({ name, reason: 'unsupported format' })
          continue
        }
        const libs = execFileSync('/usr/bin/otool', ['-L', file], { encoding: 'utf8', timeout: 5000 })
        for (const m of libs.matchAll(
          /^\s+(.+?) \(compatibility version .*?, current version ([\d.]+)/gm,
        ))
          add(m[1], m[2], name)
      }
    } catch (e) {
      skipped.push({ name, reason: e.code || 'metadata unavailable' })
    }
  }
  const properties = [
    {
      name: 'rea:coverage',
      value:
        'Partial npm and Mach-O inventory. Manifest ranges are declarations. Lockfile versions are resolutions.',
    },
    { name: 'rea:truncated', value: String(truncated) },
    { name: 'rea:skipped', value: JSON.stringify(skipped) },
  ]
  write(out, {
    bomFormat: 'CycloneDX',
    specVersion: '1.5',
    version: 1,
    metadata: {
      component: { type: 'application', name: path.basename(path.resolve(input)) },
      properties,
    },
    components: [...components.values()],
  })
  return { out, components: components.size, skipped: skipped.length, truncated }
}
const esc = (v) =>
  String(v ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
const digest = (e) => createHash('sha256').update(JSON.stringify(e)).digest('hex')
function evidence(state, ref, statement, kind = 'finding') {
  const p = read(state),
    side = state + '.findings.json'
  if (p.schema_version !== 1 || !Array.isArray(p.evidence) || !Array.isArray(p.unknowns))
    throw Error('Expected REA project snapshot v1')
  const ledger = fs.existsSync(side) ? read(side) : { target: p.target, items: [] }
  if (ledger.target !== p.target) throw Error('Findings belong to another target')
  const byId = new Map(p.evidence.map((e) => [e.id, e]))
  if (cmd === 'finding') {
    if (!['hypothesis', 'finding'].includes(kind) || !statement.trim())
      throw Error('Supply a statement and valid kind')
    const cites = [...new Set(ref.split(',').map(Number))].map((id) => {
      if (!byId.has(id)) throw Error('Missing evidence #' + id)
      return { id, hash: digest(byId.get(id)) }
    })
    ledger.items.push({ kind, statement, cites })
    const temp = side + '.' + process.pid
    write(temp, ledger)
    fs.renameSync(temp, side)
    return { side, count: ledger.items.length }
  }
  const findings = ledger.items.map((f) => {
    const refs = f.cites.map((c) =>
      byId.has(c.id) && digest(byId.get(c.id)) === c.hash
        ? `<a href="#e${Number(c.id)}">#${Number(c.id)}</a>`
        : `<strong>Missing or changed #${esc(c.id)}</strong>`,
    )
    return `<article><small>${esc(f.kind)}</small><p>${esc(f.statement)}</p>${refs.join(' · ')}</article>`
  })
  const rows = p.evidence.map(
    (e) =>
      `<article id="e${Number(e.id)}"><small>#${esc(e.id)} · ${esc(e.confidence)} · ${esc(e.source_tool)}</small><p>${esc(e.observation)}</p>${esc(e.limitation)}</article>`,
  )
  const questions = p.unknowns.map(
    (q) => `<li>${q.resolved ? 'Resolved' : 'Open'} · ${esc(q.question)}</li>`,
  )
  write(
    ref,
    `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>${esc(p.target)} | REA Craft</title>
<style>body{max-width:48rem;margin:auto;padding:5vw;color:#15293a;background:#f6f6f2;font:17px/1.55 system-ui;overflow-wrap:anywhere}article{background:white;padding:1rem 1.4rem;border-left:4px solid #137368;margin:1rem 0}article:target{background:#fff3c4}small,a{color:#086154}strong{color:#a32915}p{white-space:pre-wrap}h2{margin-top:2em}</style>
<small>REA CRAFT / ${esc(p.phase)} / ${esc(p.mode)}</small><h1>${esc(p.target)}</h1><h2>Findings and hypotheses</h2>${findings.join('') || 'None recorded'}<h2>Evidence</h2>${rows.join('') || 'None recorded'}<h2>Questions</h2><ul>${questions.join('')}</ul></html>`,
  )
  return { out: ref, findings: findings.length, evidence: rows.length }
}
async function main() {
  const [a, b, c] = args
  if (!cmd || cmd === 'help') return usage
  if (cmd === 'scaffold' && args.length === 2) return (await import('./scaffold.mjs')).scaffold(a, b)
  if (['batch', 'sbom'].includes(cmd) && args.length === 3 && c === '--deep')
    return cmd === 'batch' ? batch(a, b) : sbom(a, b)
  if ((cmd === 'finding' && [3, 4].includes(args.length)) || (cmd === 'html' && args.length === 2))
    return evidence(...args)
  if ((cmd === 'record' && args.length === 3) || (cmd === 'verify' && args.length === 2)) {
    const { flow } = await import('./flow.mjs')
    const trace = await flow(a, read(b), cmd === 'verify')
    if (c) write(c, trace)
    return { steps: trace.steps.length, status: c ? 'recorded' : 'verified' }
  }
  throw Error(usage)
}
try {
  const result = await main()
  console.log(typeof result === 'string' ? result : json(result))
} catch (e) {
  console.error(e.message)
  process.exitCode = 1
}
