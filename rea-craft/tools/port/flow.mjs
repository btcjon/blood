import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { isDeepStrictEqual } from 'node:util'

// Run only the supplied local fixture and its assets in an ephemeral context.
export async function flow(input, contract, verify) {
  if (
    !Array.isArray(contract.steps) ||
    !contract.steps.length ||
    contract.steps.length > 24 ||
    (verify && contract.version !== 1)
  )
    throw Error('Expected 1–24 steps and a v1 trace for verification')
  const initial = fs.realpathSync(input)
  const root = path.dirname(initial)
  const origin = 'https://fixture.invalid'
  const browser = await chromium.launch({ channel: 'chrome', headless: true, chromiumSandbox: true })
  try {
    const ctx = await browser.newContext({ serviceWorkers: 'block', acceptDownloads: false })
    await ctx.routeWebSocket('**/*', (ws) => ws.close())
    await ctx.route('**/*', async (route) => {
      try {
        const u = new URL(route.request().url())
        if (u.origin !== origin || route.request().method() !== 'GET') return route.abort()
        const file = fs.realpathSync(path.join(root, decodeURIComponent(u.pathname)))
        const st = fs.statSync(file)
        if (!file.startsWith(root + path.sep) || !st.isFile() || st.size > 8_388_608)
          return route.abort()
        return route.fulfill({
          path: file,
          headers: {
            'Content-Security-Policy':
              "default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; form-action 'self'; object-src 'none'; frame-src 'none'",
          },
        })
      } catch {
        return route.abort()
      }
    })
    const page = await ctx.newPage()
    page.setDefaultTimeout(3500)
    await page.goto(origin + '/' + encodeURIComponent(path.basename(initial)))
    const steps = []
    for (const [i, step] of contract.steps.entries()) {
      const { action, selector, value, observe } = step
      if (typeof selector !== 'string' || !selector || typeof observe !== 'string' || !observe)
        throw Error('Each step needs selector and observe')
      const el = page.locator(selector)
      if (action === 'fill') {
        if ((await el.getAttribute('type')) === 'password')
          throw Error('Use non-sensitive fixture fields')
        await el.fill(value)
      } else if (action === 'click') await el.click()
      else if (action === 'select') await el.selectOption(value)
      else if (action !== 'read') throw Error('Expected click, fill, select or read')
      const target = page.locator(observe)
      await target.waitFor({ state: 'visible' })
      if (step.waitText !== undefined) await target.filter({ hasText: step.waitText }).first().waitFor()
      const state = await target.evaluate((e) => ({
        text: e.innerText.trim(),
        value: e.type === 'password' ? undefined : e.value,
        checked: e.checked,
        disabled: e.disabled,
        expanded: e.getAttribute('aria-expanded'),
        hash: location.hash,
        query: location.search,
      }))
      const snapshot = JSON.parse(JSON.stringify(state))
      if (JSON.stringify(snapshot).length > 16384) throw Error('Choose a smaller observation')
      if (verify && !isDeepStrictEqual(step.expected, snapshot))
        throw Error('Step ' + (i + 1) + ' differs at ' + observe)
      steps.push({ action, selector, value, observe, waitText: step.waitText, expected: snapshot })
    }
    return { version: 1, steps }
  } finally {
    await browser.close()
  }
}
