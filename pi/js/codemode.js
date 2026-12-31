// Runs one codemode script. Deno gives it no permissions; it talks to blood-pi over stdin/stdout.
const enc = new TextEncoder(), dec = new TextDecoder();
const send = async (m) => { let b = enc.encode(JSON.stringify(m) + '\n'); while (b.length) b = b.subarray(await Deno.stdout.write(b)); };
let buf = [];
const chunk = new Uint8Array(65536);
async function line() {
  while (true) {
    const joined = buf.join(''), i = joined.indexOf('\n');
    if (i >= 0) { buf = [joined.slice(i + 1)]; return JSON.parse(joined.slice(0, i)); }
    const n = await Deno.stdin.read(chunk);
    if (n === null) Deno.exit(1);
    buf.push(dec.decode(chunk.subarray(0, n), { stream: true }));
  }
}
const init = await line();
const waiting = new Map();
let seq = 0;
const pending = () => waiting.size > 0;
let reading = false;
async function pump() {
  if (reading) return;
  reading = true;
  while (pending()) {
    const r = await line();
    const w = waiting.get(r.id);
    waiting.delete(r.id);
    if (w) r.error !== undefined ? w.reject(new Error(r.error)) : w.resolve(r.ok);
  }
  reading = false;
}
const request = (message) => new Promise((resolve, reject) => {
  const id = ++seq;
  waiting.set(id, { resolve, reject });
  send({ ...message, id }).then(pump);
});

// ---- names and declarations ----
const identifier = (name) => {
  let out = '';
  for (const c of name) out += (out === '' ? /^[A-Za-z_$]$/ : /^[A-Za-z0-9_$]$/).test(c) ? c : '_';
  return out || '_';
};
const comparable = (name) => name.toLowerCase().replace(/[^a-z0-9]/g, '');
const key = (name) => /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name) ? name : JSON.stringify(name);
function type(s, root, depth) {
  if (s === true) return 'unknown';
  if (s === false) return 'never';
  if (typeof s !== 'object' || s === null || Array.isArray(s) || depth > 8) return 'unknown';
  if (typeof s.$ref === 'string') {
    let at = root;
    for (const part of s.$ref.slice(2).split('/').filter(Boolean)) at = at?.[part.replaceAll('~1', '/').replaceAll('~0', '~')];
    return type(at, root, depth + 1);
  }
  if ('const' in s) return JSON.stringify(s.const);
  if (Array.isArray(s.enum)) return s.enum.map((v) => JSON.stringify(v)).join(' | ') || 'never';
  const either = s.anyOf ?? s.oneOf;
  if (Array.isArray(either)) return [...new Set(either.map((v) => type(v, root, depth + 1)))].join(' | ');
  if (Array.isArray(s.type)) return s.type.map((t) => type({ ...s, type: t }, root, depth + 1)).join(' | ');
  if (s.type === 'string' || s.type === 'boolean' || s.type === 'null') return s.type;
  if (s.type === 'number' || s.type === 'integer') return 'number';
  if (s.type === 'array') return `Array<${type(s.items ?? true, root, depth + 1)}>`;
  if (s.type !== 'object' && !s.properties) return 'unknown';
  const required = new Set(s.required ?? []);
  const names = Object.keys(s.properties ?? {}).sort();
  if (names.length === 0) return typeof s.additionalProperties === 'object' ? `{ [key: string]: ${type(s.additionalProperties, root, depth + 1)}; }` : s.additionalProperties === false ? '{}' : '{ [key: string]: unknown; }';
  const notes = names.some((n) => s.properties[n]?.description);
  const fields = names.map((n) => {
    const p = s.properties[n];
    const field = `${key(n)}${required.has(n) ? '' : '?'}: ${type(p, root, depth + 1)};`;
    const note = p?.description?.split(/\r?\n/).join(' ').trim();
    return notes && note ? `// ${note}\n  ${field}` : field;
  });
  return notes ? `{\n  ${fields.join('\n  ')}\n}` : `{ ${fields.join(' ')} }`;
}
const signature = (t) => `${identifier(t.name)}(args: ${type(t.schema, t.schema, 0)}): Promise<${t.output ? type(t.output, t.output, 0) : 'string'}>;`;
const sample = (t) => `${t.description.trim()}\n\ncodemode tool declaration:\n\`\`\`ts\ndeclare const tools: { ${signature(t)} };\n\`\`\``;
const catalog = init.tools;

// ---- discovery ----
const words = (text) => (text.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [])
  .filter((w) => !['a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from', 'in', 'is', 'it', 'of', 'on', 'or', 'that', 'the', 'this', 'to', 'with'].includes(w))
  .map((w) => w.length > 3 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w);
function rank(query, tools, limit) {
  const terms = new Set(words(query));
  if (!terms.size || !tools.length) return [];
  const docs = tools.map((t) => ({ t, name: new Set(words(t.name)), text: words(`${t.description} ${Object.keys(t.schema?.properties ?? {}).join(' ')}`), space: new Set(words(init.namespaces.find((n) => n.name === t.namespace)?.description ?? '')) }));
  const average = docs.reduce((s, d) => s + d.text.length, 0) / docs.length || 1;
  const found = [];
  const idf = new Map([...terms].map((term) => {
    const n = docs.filter((d) => d.name.has(term) || d.text.includes(term) || d.space.has(term)).length;
    return [term, Math.log(1 + (docs.length - n + 0.5) / (n + 0.5))];
  }));
  for (const d of docs) {
    let score = 0, covered = 0;
    for (const term of terms) {
      const count = d.text.filter((w) => w === term).length;
      const weight = (d.name.has(term) ? 3 : 0) + (d.space.has(term) ? 0.5 : 0) + (count * 2.2) / (count + 1.2 * (0.25 + 0.75 * d.text.length / average));
      if (weight > 0) covered++;
      score += idf.get(term) * weight;
    }
    if (score > 0) found.push({ t: d.t, score, covered, exact: comparable(d.t.name) === comparable(query) });
  }
  return found.sort((a, b) => b.exact - a.exact || b.covered - a.covered || b.score - a.score).slice(0, limit).map((f) => f.t);
}
const spaces = (name) => {
  const wanted = comparable(name);
  return init.namespaces.filter((n) => comparable(n.name) === wanted || comparable(n.name.replace(/^mcp__/, '')) === wanted);
};
const inSpace = (tools, space) => tools.filter((t) => t.namespace === space.name);
function searchTools(query, options) {
  if (typeof query !== 'string') throw new Error('searchTools() expects a query string');
  const limit = options?.limit ?? 8;
  if (!Number.isInteger(limit) || limit <= 0) throw new Error('searchTools() limit must be a positive integer');
  const within = options?.namespace ? spaces(options.namespace).map((n) => n.name) : undefined;
  return rank(query, within ? catalog.filter((t) => within.includes(t.namespace)) : catalog, limit).map((t) => ({ name: identifier(t.name), description: sample(t) }));
}
function describeTool(name) {
  if (typeof name !== 'string') throw new Error('describeTool() expects a tool name');
  const t = catalog.find((c) => c.name === name || identifier(c.name) === name);
  return t && sample(t);
}
function describeNamespace(name) {
  if (typeof name !== 'string') throw new Error('describeNamespace() expects a namespace name');
  const n = spaces(name)[0];
  if (!n) return undefined;
  return { name: n.name, ...(n.description ? { description: n.description } : {}), ...(n.instructions ? { instructions: n.instructions } : {}), tools: inSpace(catalog, n).map((t) => identifier(t.name)) };
}
function api(...args) {
  const first = (text) => (text.trim().split(/(?<=\.)\s|\n/)[0] ?? '') + (text.trim().split(/(?<=\.)\s|\n/).length > 1 ? ' …' : '');
  const brief = (t) => `/** ${first(t.description)} */\n${signature(t)}`;
  const namespace = (n) => {
    const tools = inSpace(catalog, n);
    let body = tools.map(brief).join('\n');
    if (body.length > 24000) body = `Tools: ${tools.map((t) => identifier(t.name)).join(', ')}`;
    return `// namespace ${n.name}${n.instructions ? `\n// ${n.instructions.trim().replaceAll('\n', '\n// ')}` : ''}\n${body}`;
  };
  const search = (query, within, limit) => {
    const found = rank(query, within ? catalog.filter((t) => t.namespace === within.name) : catalog, limit);
    return found.length ? found.map((t, i) => i < 2 ? `${t.description.trim()}\n${signature(t)}` : `${identifier(t.name)}: ${first(t.description)}`).join('\n\n') : `No tools match "${query}".`;
  };
  return args.flat().map((arg) => {
    if (arg && typeof arg === 'object') {
      const n = arg.namespace ? spaces(arg.namespace)[0] : undefined;
      if (arg.query) return search(arg.query, n, arg.limit ?? 6);
      return n ? namespace(n) : `No namespace "${arg.namespace}".`;
    }
    const text = String(arg);
    const n = spaces(text)[0];
    if (n) return namespace(n);
    const exact = catalog.filter((t) => t.name === text || identifier(t.name) === text);
    const tail = text.includes('.') ? text.replace('.', '__') : text;
    const named = exact.length ? exact : catalog.filter((t) => comparable(t.name) === comparable(tail) || comparable(t.name.replace(/^mcp__/, '')) === comparable(tail) || comparable(t.name.split('__').pop()) === comparable(tail)).slice(0, 5);
    if (named.length) return named.map((t) => `${t.description.trim()}\n${signature(t)}`).join('\n\n');
    return search(text, undefined, 6);
  }).join('\n\n');
}

// ---- output, store, images ----
const out = [], logs = [];
let size = 0, count = 0;
const grow = (n) => {
  size += n;
  if (++count > 100000 || size > 16777216) throw new Error('Script output is too large; write large data to a file with a tool instead');
};
const show = (v) => typeof v === 'string' ? v : (JSON.stringify(v) ?? String(v));
const text = (v) => { const s = show(v); grow(s.length); out.push({ type: 'text', text: s }); };
for (const k of ['log', 'info', 'warn', 'error', 'debug']) console[k] = (...a) => { const s = a.map(show).join(' '); grow(s.length); logs.push(s); };
const KINDS = [['image/png', 'iVBORw0KGgo'], ['image/jpeg', '/9j/'], ['image/gif', 'R0lGOD'], ['image/webp', 'UklGR']];
const image = (value) => {
  let data, url;
  if (typeof value === 'string') url = value;
  else if (value && typeof value.image_url === 'string') url = value.image_url;
  else if (value && value.type === 'image') data = value.data;
  if (url !== undefined) {
    if (/^https?:/i.test(url)) throw new Error('image() does not accept remote URLs; pass a base64 data: URL');
    const m = /^data:[^;,]*;base64,(.*)$/s.exec(url);
    if (!m) throw new Error('image() expects a base64 data: URL, an { image_url } object, or an image block');
    data = m[1];
  }
  if (typeof data !== 'string') throw new Error('image() expects a base64 data: URL, an { image_url } object, or an image block');
  const kind = KINDS.find(([, magic]) => data.startsWith(magic));
  if (!kind) throw new Error('image() accepts PNG, JPEG, GIF, and WebP images');
  grow(data.length);
  out.push({ type: 'image', mimeType: kind[0], data });
};
const Exit = Symbol('exit');
const exit = () => { throw Exit; };
const values = new Map();
for (const write of init.store) {
  for (const k of write.delete) values.delete(k);
  for (const [k, v] of Object.entries(write.set)) values.set(k, JSON.stringify(v));
}
const writes = new Map();
const store = (k, v) => {
  if (typeof k !== 'string') throw new Error('store() expects a string key');
  if (v === undefined) { values.delete(k); writes.set(k, undefined); return; }
  const json = JSON.stringify(v);
  if (json === undefined) throw new Error(`store() value for "${k}" is not JSON serializable`);
  if (json.length > 262144) throw new Error(`store() value for "${k}" is too large (${json.length} characters of JSON; at most 262144)`);
  let total = json.length;
  for (const [other, stored] of values) if (other !== k) total += stored.length;
  if (total > 1048576) throw new Error('store() values are too large together (at most 1048576 characters of JSON)');
  values.set(k, json);
  writes.set(k, json);
};
const load = (k) => values.has(k) ? JSON.parse(values.get(k)) : undefined;

// ---- tools and models ----
const call = (t, args) => request({ call: t.name, args: args ?? {} });
const tools = new Proxy({}, {
  get(_, name) {
    if (typeof name !== 'string') return undefined;
    const exact = catalog.find((t) => identifier(t.name) === name || t.name === name);
    const close = exact ? [exact] : catalog.filter((t) => comparable(t.name) === comparable(name));
    if (close.length !== 1) return undefined;
    return (args) => call(close[0], args);
  },
  ownKeys: () => catalog.map((t) => identifier(t.name)),
  getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }),
});
const ALL_TOOLS = catalog.map((t) => ({ name: identifier(t.name), description: sample(t) }));
const lookup = (fn) => async (...args) => fn(...args);
const model = (op, ...args) => request({ model: op, args });
const models = {
  getModelsOfType: (kind, provider) => model('list', kind, provider ?? null),
  getAvailableOfType: (kind, provider) => model('available', kind, provider ?? null),
  getModelOfType: async (kind, provider, id) => (await model('list', kind, provider)).find((m) => m.id === id),
  classify: (m, context) => model('classify', m ?? null, context ?? null),
  generateImages: (m, context, options) => model('images', m ?? null, context ?? null, options ?? null),
};

// ---- run ----
let failed = false, errorText = '';
const made = [];
const refuse = async (message) => { await send({ refused: message }); Deno.exit(0); };
try {
  const source = init.code.split('\n');
  const marker = '// @options:';
  const late = source.findIndex((l, i) => i > 0 && l.trimStart().startsWith(marker));
  if (late !== -1) await refuse(`The ${marker} line must be the first line of the input; found one on line ${late + 1}`);
  let options = {};
  if (source[0].trimStart().startsWith(marker)) {
    const supported = '`max_output_tokens` and `timeout_ms`';
    try { options = JSON.parse(source[0].trimStart().slice(marker.length).trim()); }
    catch (e) { await refuse(`@options must be valid JSON with supported fields ${supported}: ${e.message}`); }
    if (!options || typeof options !== 'object' || Array.isArray(options)) await refuse(`@options must be a JSON object with supported fields ${supported}`);
    for (const k of Object.keys(options)) if (k !== 'max_output_tokens' && k !== 'timeout_ms') await refuse(`@options only supports ${supported}; got \`${k}\``);
    const { max_output_tokens: max, timeout_ms: timeout } = options;
    if (max !== undefined && !(Number.isSafeInteger(max) && max >= 0)) await refuse('@options field `max_output_tokens` must be a non-negative safe integer');
    if (timeout !== undefined && !(Number.isSafeInteger(timeout) && timeout > 0 && timeout <= 2147483647)) await refuse('@options field `timeout_ms` must be a positive integer up to 2147483647');
    source[0] = '';
  }
  made.push(options.max_output_tokens ?? 10000);
  if (options.timeout_ms) await send({ deadline: options.timeout_ms });
  const F = Object.getPrototypeOf(async () => {}).constructor;
  const script = new F('tools', 'ALL_TOOLS', 'text', 'image', 'exit', 'store', 'load', 'api', 'searchTools', 'describeTool', 'describeNamespace', 'models', source.join('\n'));
  const result = await script(tools, ALL_TOOLS, text, image, exit, store, load, lookup(api), lookup(searchTools), lookup(describeTool), lookup(describeNamespace), models);
  if (result !== undefined) text(result);
} catch (e) {
  if (e !== Exit) { failed = true; errorText = `${e?.name ?? 'Error'}: ${e?.message ?? String(e)}`; }
}

// Lay the output out as pi does: numbered texts, images, then the console block.
const total = out.filter((i) => i.type === 'text').length;
let index = 0;
const items = out.map((i) => i.type === 'image' ? i : { type: 'text', text: total > 1 ? `==> text ${++index}/${total} <==\n${i.text}` : i.text });
if (logs.length) items.push({ type: 'text', text: `<console_output>\n${logs.join('\n')}\n</console_output>` });
if (failed) items.push({ type: 'text', text: `Script error:\n${errorText}` });
const writesOut = { set: {}, delete: [] };
if (!failed) for (const [k, json] of writes) json === undefined ? writesOut.delete.push(k) : (writesOut.set[k] = JSON.parse(json));
const images = items.filter((i) => i.type === 'image');
const budget = (made[0] ?? 10000) * 4;
const combined = items.filter((i) => i.type === 'text').map((i) => i.text).join('\n');
let full = null, parts = items;
if (combined.length > budget) {
  const head = Math.floor(budget / 2), removed = combined.length - budget;
  full = combined;
  parts = [{ type: 'text', text: `Warning: truncated output (original token count: ${Math.ceil(combined.length / 4)})\nTotal output lines: ${combined.split('\n').length}\n\n${combined.slice(0, head)}…${Math.ceil(removed / 4)} tokens truncated…${combined.slice(combined.length - (budget - head))}` }, ...images];
}
await send({ done: parts, full, failed, store: Object.keys(writesOut.set).length || writesOut.delete.length ? writesOut : null });
Deno.exit(0);
