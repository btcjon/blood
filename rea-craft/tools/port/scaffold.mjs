import { readFileSync } from 'node:fs'
import fs from 'node:fs'
import path from 'node:path'
import ts from 'typescript'

// Extract declarations only. Never import or run the input project.
export function scaffold(input, out) {
  const declarations = [],
    files = [],
    routes = new Set(),
    warnings = []
  let bytes = 0
  function visit(file) {
    const st = fs.lstatSync(file)
    if (st.isDirectory()) {
      for (const child of fs.readdirSync(file).sort()) {
        if (
          !child.startsWith('.') &&
          !['node_modules', 'vendor', 'dist', 'build', 'target', '__pycache__'].includes(child)
        )
          visit(path.join(file, child))
      }
      return
    }
    if (!st.isFile() || !/\.(?:[cm]?[jt]sx?|go|py|rs)$/.test(file)) return
    if (files.length >= 500 || (bytes += st.size) > 8_388_608)
      throw Error('Select a smaller source tree (500 files, 8 MiB)')
    const src = fs.readFileSync(file, 'utf8')
    const origin = path.relative(input, file) || path.basename(file)
    files.push(origin)
    for (const m of src.matchAll(
      /\b(?:app|router)\.(get|post|put|patch|delete)\s*\(\s*['"]([^'"\r\n]+)['"]/gi,
    ))
      routes.add(m[1].toUpperCase() + ' ' + m[2])
    const add = (kind, name, params, returns, line) =>
      declarations.push({ kind, name, params, returns, origin, line })
    if (/\.(py|go|rs)$/.test(file)) {
      warnings.push(origin + ' uses best-effort single-line signatures')
      for (const [i, line] of src.split('\n').entries()) {
        const m = line.match(
          /^\s*(?:(?:pub|async)\s+)*(def|func|fn)\s+(\w+)\s*\(([^)]*)\)\s*(?:->\s*)?([^:{]*)/,
        )
        if (!m) continue
        const params = m[3]
          .split(',')
          .map((s) => s.trim())
          .filter((x) => x && x !== 'self')
          .map((s) => {
            const [name, type] = s
              .split('=')[0]
              .trim()
              .split(m[1] === 'func' ? /\s+/ : /\s*:\s*/)
            return { name, type }
          })
        add('function', m[2], params, m[4].trim(), i + 1)
      }
      return
    }
    const tree = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true)
    if (tree.parseDiagnostics.length) throw Error('Syntax error in ' + origin)
    const field = (p) => ({ name: p.name.getText(tree), type: p.type?.getText(tree) })
    for (const n of tree.statements) {
      const line = tree.getLineAndCharacterOfPosition(n.getStart(tree)).line + 1
      const fn = (name, f) => add('function', name, f.parameters.map(field), f.type?.getText(tree), line)
      if (ts.isFunctionDeclaration(n) && n.name) fn(n.name.text, n)
      if (ts.isVariableStatement(n))
        for (const d of n.declarationList.declarations)
          if (
            d.initializer &&
            (ts.isArrowFunction(d.initializer) || ts.isFunctionExpression(d.initializer))
          )
            fn(d.name.getText(tree), d.initializer)
      if (ts.isEnumDeclaration(n)) add('enum', n.name.text, n.members.map(field), null, line)
      const shape = ts.isTypeAliasDeclaration(n) ? n.type : n
      if (
        n.name &&
        (ts.isInterfaceDeclaration(shape) || ts.isTypeLiteralNode(shape) || ts.isClassDeclaration(shape))
      ) {
        add(
          'struct',
          n.name.text,
          shape.members
            .filter((m) => ts.isPropertySignature(m) || ts.isPropertyDeclaration(m))
            .map(field),
          null,
          line,
        )
        for (const m of shape.members)
          if (ts.isMethodDeclaration(m) || ts.isMethodSignature(m))
            fn(n.name.text + '_' + m.name.getText(tree), m)
      }
    }
  }
  visit(input)
  if (!declarations.length) throw Error('No supported declarations found')
  const ids = new Set()
  function id(prefix, name, used) {
    const base = prefix + name.replace(/[^a-zA-Z0-9_]/g, '_').slice(0, 60)
    let value = base
    for (let n = 2; used.has(value); n++) value = base + '_' + n
    used.add(value)
    return value
  }
  const types = {
    string: 'str',
    str: 'str',
    String: 'str',
    number: 'f64',
    float: 'f64',
    float64: 'f64',
    boolean: 'bool',
    bool: 'bool',
    int: 'i64',
    int64: 'i64',
    i64: 'i64',
    u64: 'u64',
  }
  const defaults = { str: '""', bool: 'false', i64: '0i64', u64: '0u64', f64: '0.0' }
  let code =
    'namespace rewrite\n\n// Unverified declarations. See conversion.json for source locations and original types.\n'
  for (const d of declarations) {
    d.symbol = id(d.kind === 'function' ? 'stub_' : 'Port_', d.name, ids)
    const names = new Set()
    const type = (t) => {
      if (Object.hasOwn(types, t)) return types[t]
      warnings.push(d.symbol + ' uses str for ' + (t || 'an absent annotation'))
      return 'str'
    }
    const members = d.params.map(
      (p) =>
        id(d.kind === 'enum' ? 'V_' : 'p_', p.name, names) +
        (d.kind === 'enum' ? '' : ': ' + type(p.type)),
    )
    if (d.kind === 'function') {
      const result = /^(void|None|\(\))$/.test(d.returns) ? null : type(d.returns)
      code += `\n// TODO implement and compare\npub fn ${d.symbol}(${members.join(', ')})${result ? ' -> ' + result : ''} { ${result ? defaults[result] : ''} }\n`
    } else {
      if (!members.length) members.push(d.kind === 'enum' ? 'Pending' : 'pending: bool')
      code += `\npub ${d.kind} ${d.symbol} {\n    ${members.join(',\n    ')}\n}\n`
    }
  }
  code += '\npub fn main() -> u8 { 1u8 }\n'
  const manifest = readFileSync(new URL('../../workspace.blood', import.meta.url), 'utf8')
  const version = manifest.match(/^\s*toolchain:\s*"(\d+\.\d+\.\d+)"/m)?.[1]
  if (!version) throw Error('Missing tested Blood toolchain version')
  fs.mkdirSync(out)
  fs.mkdirSync(path.join(out, 'src'))
  const write = (name, body) => fs.writeFileSync(path.join(out, name), body, { flag: 'wx' })
  write('package.blood', 'Package {\n    name: "rewrite"\n    toolchain: "' + version + '"\n    entry: "rewrite.main"\n    caps: []\n}\n')
  write('src/rewrite.blood', code)
  write(
    'conversion.json',
    JSON.stringify(
      { status: 'unverified', toolchain: version, files, declarations, routes: [...routes], warnings },
      null,
      2,
    ) + '\n',
  )
  write(
    'README.md',
    '# Generated Blood starter\n\nRun `blood check` here. Replace stubs and the failing entry point. Check conversion.json for approximations. Compare with the original using `blood-rea-craft port new` and `port run` before claiming parity.\n',
  )
  return { out, status: 'unverified', declarations: declarations.length, warnings: warnings.length }
}
