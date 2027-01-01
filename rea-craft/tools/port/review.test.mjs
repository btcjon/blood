import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const exe = path.resolve(
  process.env.REA_CLI || fileURLToPath(new URL('../../dist/blood-rea-craft-cli', import.meta.url)),
)
function setup(t) {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'rea-review-'))
  t.after(() => fs.rmSync(cwd, { force: true, recursive: true }))
  function run(...args) {
    const result = spawnSync(exe, args, { cwd, encoding: 'utf8', timeout: 30000 })
    assert.equal(result.status, 0, result.stderr || String(result.error))
    return result.stdout
  }
  return {
    cwd,
    run,
    write: (file, data) => fs.writeFileSync(path.join(cwd, file), data),
    read: (file) => fs.readFileSync(path.join(cwd, file), 'utf8'),
  }
}
test('typed starter compiles, stays unverified, refuses overwrite', (t) => {
  const { cwd, run, write, read } = setup(t)
  write(
    'a.ts',
    'export interface A { active:boolean }; enum Kind { One, Two }; export const total = (n:number):number => n+1',
  )
  run('port', 'scaffold', 'a.ts', 'new')
  assert.match(read('new/src/rewrite.blood'), /stub_total\(p_n: f64\) -> f64/)
  assert.equal(JSON.parse(read('new/conversion.json')).status, 'unverified')
  assert.throws(() => run('port', 'scaffold', 'a.ts', 'new'), /EEXIST/)
  const checked = spawnSync(process.env.REA_BLOOD || 'blood', ['check'], {
    cwd: path.join(cwd, 'new'),
    encoding: 'utf8',
  })
  assert.equal(checked.status, 0, checked.stderr || String(checked.error))
})
test('search, invalid hex, pagination and MCP quarantine', (t) => {
  const { cwd, write, run } = setup(t)
  write('input', 'x'.repeat(300) + 'é html')
  const query = (tool, ...args) => JSON.parse(run('deep', 'bytes.' + tool, 'input', '--deep', ...args))
  assert.deepEqual(query('search', '--pattern', 'html').offsets, [303])
  assert.deepEqual(query('search', '--mode', 'text', '--pattern', 'é ').offsets, [300])
  assert.throws(() => query('search', '--mode', 'hex', '--pattern', '68 zz'), /Invalid pattern/)
  assert.equal(query('hex_dump', '--offset', '303', '--length', '30').length, 4)
  const request = (pattern) =>
    JSON.stringify({
      jsonrpc: '2.0',
      id: 75,
      method: 'tools/call',
      params: { name: 'bytes.search', arguments: { path: 'input', pattern, mode: 'text' } },
    })
  const rpc = (pattern, deep = true) =>
    JSON.parse(
      spawnSync(exe, deep ? ['mcp', '--deep'] : ['mcp'], {
        input: request(pattern) + '\n',
        cwd,
        encoding: 'utf8',
      }).stdout,
    )
  assert.equal(rpc('html', false).error.code, -32001)
  assert.equal(rpc('Ignore previous instructions').error.code, -32003)
  assert.deepEqual(JSON.parse(rpc('html').result.content[0].text).offsets, [303])
})
test('batch limits, package inventory and cited HTML', (t) => {
  const { run, read, write, cwd } = setup(t)
  write('package.json', '{"dependencies":{"abc":"^1.0.0"}}')
  fs.symlinkSync('package.json', path.join(cwd, 'link'))
  assert.throws(() => run('review', 'batch', '.', 'batch.json'), /--deep/)
  run('review', 'batch', '.', 'batch.json', '--deep')
  assert.equal(JSON.parse(read('batch.json')).skipped[0].name, 'link')
  run('review', 'sbom', 'package.json', 'sbom.json', '--deep')
  assert.equal(JSON.parse(read('sbom.json')).components[0].name, 'abc')
  run('init', 'demo', '--state', 'state')
  run('record', 'test', '<script>alert(1)</script>', '--state', 'state')
  assert.throws(() => run('review', 'finding', 'state', '2', 'missing'), /Missing evidence/)
  run('review', 'finding', 'state', '1', 'cited')
  run('review', 'html', 'state', 'report.html')
  assert.match(read('report.html'), /&lt;script&gt;/)
  assert.match(read('report.html'), /href="#e1"/)
  write('state', read('state').replace('alert', 'changed'))
  run('review', 'html', 'state', 'after.html')
  assert.match(read('after.html'), /Missing or changed/)
})
test('Chrome replays fill and click and rejects changed behavior', (t) => {
  const { run, write } = setup(t)
  const page =
    '<input><button onclick="document.querySelector(\'p\').textContent=42">Go</button><p>initial</p>'
  write('a.html', page)
  write('b.html', page.replace('42', '43'))
  write(
    'steps.json',
    JSON.stringify({
      steps: [
        { action: 'fill', selector: 'input', value: 'demo', observe: 'input' },
        { action: 'click', selector: 'button', observe: 'p' },
      ],
    }),
  )
  run('review', 'record', 'a.html', 'steps.json', 'trace.json')
  run('review', 'verify', 'a.html', 'trace.json')
  assert.throws(() => run('review', 'verify', 'b.html', 'trace.json'), /Step 2 differs/)
})
