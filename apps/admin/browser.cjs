// Optional integration test with the compiled Blood app and Playwright Chromium.
const { chromium } = require('playwright')
const { spawn, execFileSync } = require('node:child_process')
const { randomBytes } = require('node:crypto')
const assert = require('node:assert/strict')
const binary = process.argv[2]
const env = { ...process.env, OATH_ADMIN_KEY: randomBytes(32).toString('hex') }
const inspect = () => execFileSync(binary, ['inspect', 'acct_100'], { env, encoding: 'utf8' })

async function check() {
  const browser = await chromium.launch()
  const server = spawn(binary, ['demo'], { env, stdio: ['ignore', 'pipe', 'inherit'] })
  try {
    await new Promise((resolve, reject) => {
      server.on('error', reject)
      server.once('exit', () => reject(Error('Could not start demo')))
      server.stdout.once('data', resolve)
    })
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 } })
    p.setDefaultTimeout(6000)
    await p.goto('http://127.0.0.1:14319/')
    await p.fill('#key', env.OATH_ADMIN_KEY)
    await p.click('form button')
    await p.waitForSelector('.tile')
    assert.equal(await p.locator('.tile').count(), 11)
    const markers = p.locator('.tile[aria-pressed=true] .orbit g[fill=currentColor] circle')
    assert.equal(await markers.count(), 8)
    assert(inspect().includes('8 active'))
    await p.click('[data-user=acct_101].tile')
    await p.waitForSelector('#acct_101')
    await p.fill('[type=search]', 'Mira')
    assert.equal(await p.locator('button.row:visible').count(), 1)
    await p.click('button.row:visible')
    const handle = await p.locator('#acct_100 [data-revoke]').first().getAttribute('data-revoke')
    const target = '[data-revoke="' + handle + '"]'
    await p.click(target)
    await p.click('#cancel')
    assert(inspect().includes(handle))
    await p.click(target)
    assert(await p.isDisabled('#confirm'))
    await p.selectOption('#reason', 'incident')
    await p.click('#confirm')
    await p.waitForSelector(target, { state: 'detached' })
    assert.equal(await markers.count(), 7)
    assert(inspect().includes('7 active'))
    await p.click('#history')
    await p.waitForSelector('text=admin.session.revoked')
    await p.setViewportSize({ width: 390, height: 844 })
    await p.click('#directory')
    await p.fill('[type=search]', '')
    await p.click('button.row[data-user=acct_111]')
    await p.waitForSelector('text=No active sessions.')
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= 390))
    for (const action of ['suspend', 'restore', 'suspend', 'delete']) {
      const control = '#acct_111 [data-action=' + action + ']'
      await p.click(control)
      await p.selectOption('#reason', 'user_request')
      if (action === 'delete') {
        await p.fill('#confirmation', 'wrong')
        assert(await p.isDisabled('#confirm'))
        await p.fill('#confirmation', 'acct_111')
      }
      await p.click('#confirm')
      await p.waitForSelector(control, { state: 'detached' })
    }
    assert.equal(await p.locator('#acct_111').count(), 0)
    await p.click('#lock')
    assert.equal(await p.locator('article').count(), 0)
  } finally {
    server.kill()
    await browser.close()
  }
}
check().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
