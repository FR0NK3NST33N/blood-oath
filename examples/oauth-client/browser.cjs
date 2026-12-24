// Optional end-to-end check against the disposable issuer started by run.py.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')

async function check() {
  const origin = process.argv[2]
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(6000)
    const click = name => page.getByRole('button', { name, exact: true }).click()
    const heading = name => page.getByRole('heading', { name, exact: true }).waitFor()
    await page.goto(origin)
    await click('Sign in with Blood Oath')
    await click('Create account')
    await heading('Create account')
    for (const [name, value] of Object.entries({ name: 'Ada', email: 'ada@example.org', password: 'sample password' })) {
      await page.locator('input[name="' + name + '"]').fill(value)
    }
    await click('Create account')
    await heading('Allow access?')
    await page.getByText(origin, { exact: true }).waitFor()
    await click('Allow access')
    await heading('Hello, Ada')
    assert.equal(page.url(), origin + '/')
    await click('Rotate tokens')
    await heading('Hello, Ada')
    await click('Sign out of Notes')
    await heading('Notes')
    assert.equal(page.url(), origin + '/')
    console.log('Chromium registration, consent, return to Notes, refresh and logout passed')
  } finally {
    await browser.close()
  }
}
check().catch(error => { console.error(error.message); process.exitCode = 1 })
