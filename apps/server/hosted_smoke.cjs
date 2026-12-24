// Optional integration test using Playwright Chromium and the compiled server.
const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const { createServer } = require('node:http')
const { createHmac, randomBytes } = require('node:crypto')
const { once } = require('node:events')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const assert = require('node:assert/strict')

function totp(secret) {
  const bits = [...secret].map(c => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5,'0')).join('')
  const key = Buffer.from(bits.match(/.{8}/g).map(b => parseInt(b,2)))
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now()/30000)))
  const hash = createHmac('sha1',key).update(counter).digest()
  return ((hash.readUInt32BE(hash[19]&15)&0x7fffffff)%1000000).toString().padStart(6,'0')
}

const issuer = process.argv.includes('--issuer')
const redirectUri = 'https://notes.example.org/callback'

async function checkIssuer(page, origin, login, heading, click) {
  const oauth = require('oauth4webapi')
  const as = {issuer:origin,token_endpoint:origin+'/oauth/token',revocation_endpoint:origin+'/oauth/revoke',
    authorization_response_iss_parameter_supported:true}
  const client = {client_id:'notes',token_endpoint_auth_method:'none'}
  const options = {[oauth.allowInsecureRequests]:true} // Local test server only.
  const verifier = oauth.generateRandomCodeVerifier()
  const state = oauth.generateRandomState()
  const params = new URLSearchParams({client_id:client.client_id,redirect_uri:redirectUri,
    response_type:'code',scope:'profile',state,code_challenge_method:'S256',
    code_challenge:await oauth.calculatePKCECodeChallenge(verifier)})
  await page.route(redirectUri+'**', route=>route.fulfill({status:200,body:'Callback'}))
  await page.goto(origin+'/oauth/authorize?'+params)
  await login('sample password')
  await heading('Allow access?')
  await page.getByText('Notes wants to read', {exact:false}).waitFor()
  await click('Allow access')
  await page.waitForURL(redirectUri+'**')
  const callback = oauth.validateAuthResponse(as,client,new URL(page.url()),state)
  const exchange = await oauth.authorizationCodeGrantRequest(as,client,oauth.None(),callback,redirectUri,verifier,options)
  const pair = await oauth.processAuthorizationCodeResponse(as,client,exchange)
  const response = await oauth.refreshTokenGrantRequest(as,client,oauth.None(),pair.refresh_token,options)
  const fresh = await oauth.processRefreshTokenResponse(as,client,response)
  const profile = await fetch(origin+'/oauth/profile',{headers:{Authorization:'Bearer '+fresh.access_token}})
  assert.equal((await profile.json()).name,'Ada')
  await oauth.processRevocationResponse(await oauth.revocationRequest(as,client,oauth.None(),fresh.refresh_token,options))
  await page.goto(origin+'/oauth/authorize?'+params)
  await heading('Allow access?')
  await click('Deny access')
  await page.waitForURL(redirectUri+'**')
  assert.equal(new URL(page.url()).searchParams.get('error'),'access_denied')
  await page.goto(origin+'/auth')
  console.log('Independent oauth4webapi exchange, refresh, revocation and hosted consent passed')
}

async function test() {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(),'oath-hosted-'))
  const mail = []
  const relay = createServer(async (req,res)=>{
    let text = ''
    for await (const chunk of req) text += chunk
    mail.push(JSON.parse(text).text.match(/http:\/\/localhost:\d+\/auth#\S+/)[0])
    res.writeHead(202).end()
  })
  const socket = createServer()
  socket.listen(0,'127.0.0.1')
  await once(socket,'listening')
  const port = socket.address().port
  socket.close()
  relay.listen(0,'127.0.0.1')
  await once(relay,'listening')
  const origin = 'http://localhost:'+port
  const config = {origin,port,bind:'127.0.0.1',database:'test.db',google:false,github:false,hostedUi:true,
    appName:'North & Wind',uiTheme:'forest',mail:true,passkeys:true,password:{requireEmailVerification:true}}
  if(issuer) config.oauthClients=[{id:'notes',name:'Notes',redirectUri}]
  fs.writeFileSync(path.join(directory,'test.json'),JSON.stringify(config))
  const server = spawn(path.resolve(__dirname,'../../bin/oath'),['serve','--config','test.json'],{
    cwd:directory,stdio:'inherit',env:{...process.env,OATH_MFA_KEY:randomBytes(32).toString('hex'),
      OATH_MAIL_URL:'http://127.0.0.1:'+relay.address().port+'/send',OATH_MAIL_FROM:'test@example.org',OATH_MAIL_TOKEN:'test'}
  })
  let browser, page
  try {
    browser = await chromium.launch()
    page = await browser.newPage()
    page.setDefaultTimeout(5000)
    const errors = []
    page.on('pageerror',e=>errors.push(e.message))
    page.on('console',m=>{if(m.type()==='error') errors.push(m.text())})
    const cdp = await page.context().newCDPSession(page)
    await cdp.send('WebAuthn.enable')
    await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'internal',
      hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}})
    const click = name=>page.getByRole('button',{name,exact:true}).click()
    const heading = name=>page.getByRole('heading',{name,exact:true}).waitFor()
    const fill = (name,v)=>page.locator('input[name="'+name+'"]').fill(v)
    const email = 'ada@example.org'
    const login = async password=>{
      await heading('Welcome back')
      await fill('email',email)
      await fill('password',password)
      await click('Sign in')
    }
    const follow = async ()=>{
      for(let i=0;i<60 && !mail.length;i++) await new Promise(resolve=>setTimeout(resolve,100))
      assert.ok(mail.length)
      await page.goto(mail.shift())
      await page.waitForURL(origin+'/auth')
    }
    await page.goto(origin+'/auth')
    await heading('Welcome back')
    assert.equal(await page.locator('#brand').textContent(),config.appName)
    for(const width of [1280,360]) {
      await page.setViewportSize({width,height:820})
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    }
    await click('Create account')
    await fill('name','Ada')
    await fill('email',email)
    await fill('password','sample password')
    await click('Create account')
    await heading('Verify your email')
    await page.getByText(/Email sent/).waitFor()
    await follow()
    await click('Verify email')
    await page.getByText('Email verified.').waitFor()
    if(issuer) await checkIssuer(page,origin,login,heading,click)
    else await login('sample password')
    await heading('Your account')
    await click('Review')
    await click('Back to account')
    await click('Change')
    await fill('currentPassword','sample password')
    await fill('newPassword','different password')
    await click('Save password')
    await page.getByText('Password updated.').waitFor()
    await click('Sign out')
    await click('Forgot password?')
    await fill('email',email)
    await click('Send reset link')
    await follow()
    await fill('newPassword','replacement password')
    await click('Reset password')
    await login('replacement password')
    await click('Manage')
    await fill('label','Laptop')
    await click('Add passkey')
    await page.getByText('Laptop').waitFor()
    await click('Back to account')
    await click('Set up')
    await heading('Set up authenticator')
    assert.ok(await page.locator('img').evaluate(img=>img.naturalWidth>0))
    await fill('code',totp(await page.locator('code').textContent()))
    await click('Confirm setup')
    await heading('Recovery codes')
    const codes = (await page.locator('code').textContent()).split('\n')
    assert.equal(codes.length,10)
    await click('I saved my codes')
    await click('Sign out')
    await click('Sign in with a passkey')
    await heading('Two-step sign-in')
    await fill('code',codes[0])
    await click('Verify')
    await heading('Your account')
    await click('Review')
    page.once('dialog',d=>d.accept())
    await click('Sign out everywhere')
    await heading('Welcome back')
    assert.deepEqual(errors,[])
    console.log('Hosted account, verification, password change, recovery, passkey, MFA and sessions passed')
  } catch(error) {
    if(page) console.error(await page.locator('#notice').textContent({timeout:500}).catch(()=>''),await page.title())
    throw error
  } finally {
    await browser?.close()
    if(server.exitCode===null) {server.kill(); await once(server,'exit')}
    relay.close()
    fs.rmSync(directory,{recursive:true,force:true})
  }
}
test().catch(error=>{console.error(error);process.exitCode=1})
