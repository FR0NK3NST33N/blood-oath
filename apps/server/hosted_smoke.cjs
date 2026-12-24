// Optional integration test using Playwright Chromium and the compiled server.
const { chromium } = require('playwright')
const { spawn, execFileSync } = require('node:child_process')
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

const openid = process.argv.includes('--openid')
const issuer = openid || process.argv.includes('--issuer')
const redirectUri = 'https://notes.example.org/callback'

async function checkIssuer(page, origin, login, heading, click) {
  const oauth = require('oauth4webapi')
  const options = {[oauth.allowInsecureRequests]:true} // Local test server only.
  const base = new URL(origin)
  const as = openid ? await oauth.processDiscoveryResponse(base,await oauth.discoveryRequest(base,options)) :
    {issuer:origin,token_endpoint:origin+'/oauth/token',revocation_endpoint:origin+'/oauth/revoke',
    authorization_response_iss_parameter_supported:true}
  const client = {client_id:'notes',token_endpoint_auth_method:'none'}
  const nonce = oauth.generateRandomNonce()
  const verifier = oauth.generateRandomCodeVerifier()
  const state = oauth.generateRandomState()
  const params = new URLSearchParams({client_id:client.client_id,redirect_uri:redirectUri,
    response_type:'code',scope:'profile',state,code_challenge_method:'S256',
    code_challenge:await oauth.calculatePKCECodeChallenge(verifier)})
  if(openid) {
    params.set('scope','openid profile')
    params.set('nonce',nonce)
  }
  await page.route(redirectUri+'**', route=>route.fulfill({status:200,body:'Callback'}))
  await page.goto(as.authorization_endpoint+'?'+params)
  await login('sample password')
  await heading('Allow access?')
  await page.getByText('Notes wants to read', {exact:false}).waitFor()
  if(openid) await page.getByText('https://api.example.org',{exact:true}).waitFor()
  await click('Allow access')
  await page.waitForURL(redirectUri+'**')
  const callback = oauth.validateAuthResponse(as,client,new URL(page.url()),state)
  const exchange = await oauth.authorizationCodeGrantRequest(as,client,oauth.None(),callback,redirectUri,verifier,options)
  const pair = await oauth.processAuthorizationCodeResponse(as,client,exchange,openid?{expectedNonce:nonce,requireIdToken:true}:{})
  if(openid) {
    assert.equal(JSON.parse(Buffer.from(pair.access_token.split('.')[0],'base64url')).typ,'at+jwt')
    await oauth.validateApplicationLevelSignature(as,exchange,options)
    const claims=oauth.getValidatedIdTokenClaims(pair)
    assert.equal(claims.nonce,nonce)
    assert.equal(claims.aud,client.client_id)
    assert.equal(claims.iss,origin)
    assert.ok(claims.exp>claims.iat && claims.exp-claims.iat<=300)
    const info=await oauth.userInfoRequest(as,client,pair.access_token,options)
    const user=await oauth.processUserInfoResponse(as,client,claims.sub,info)
    assert.equal(user.name,'Ada')
    console.log('OpenID discovery, RS256 JWKS verification, nonce, audience and UserInfo passed')
  } else assert.equal(pair.id_token,undefined)
  const response = await oauth.refreshTokenGrantRequest(as,client,oauth.None(),pair.refresh_token,options)
  const fresh = await oauth.processRefreshTokenResponse(as,client,response)
  const profile = await fetch(openid?as.userinfo_endpoint:origin+'/oauth/profile',{headers:{Authorization:'Bearer '+fresh.access_token}})
  assert.equal((await profile.json()).name,'Ada')
  await oauth.processRevocationResponse(await oauth.revocationRequest(as,client,oauth.None(),fresh.refresh_token,options))
  await page.goto(as.authorization_endpoint+'?'+params)
  await heading('Allow access?')
  await click('Deny access')
  await page.waitForURL(redirectUri+'**')
  assert.equal(new URL(page.url()).searchParams.get('error'),'access_denied')
  await page.goto(origin+'/auth')
  console.log('Independent oauth4webapi exchange, refresh, revocation and hosted consent passed')
}

// Exercise presentation changes with the public settings returned by the real server.
async function checkAppearance(page,origin) {
  const url=origin+'/auth/settings'
  const settings=await (await page.request.get(url)).json()
  assert.equal(settings.appearance.layout,'centered')
  assert.equal(settings.appearance.logo,'keyhole')
  await page.route(origin+'/images/*',route=>route.fulfill({
    contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><circle cx="20" cy="20" r="20"/></svg>'
  }))
  const appearance={...settings.appearance,layout:'split',mode:'system',logo:'original',heading:'Welcome <b>home</b>',
    font:'sans',primaryColor:'#ffff00',providerOrder:['github','discord'],privacy:'/privacy',showPoweredBy:false}
  await page.route(url,route=>route.fulfill({json:{...settings,providers:['google','github'],appearance}}))
  const open=async()=>{
    await page.goto(origin+'/auth')
    await page.getByRole('heading',{name:appearance.heading,exact:true}).waitFor()
    assert.equal(await page.locator('h1 b').count(),0)
  }
  await page.emulateMedia({colorScheme:'dark'})
  await open()
  assert.equal(await page.locator('html').getAttribute('data-mode'),'dark')
  assert.ok(await page.locator('#original').isVisible())
  assert.ok(await page.locator('canvas').isVisible())
  assert.deepEqual(await page.getByRole('button',{name:/Continue with/}).allTextContents(),['Continue with GitHub','Continue with Google'])
  assert.equal(await page.locator('footer').innerText(),'Privacy')
  assert.equal(await page.locator('footer a').getAttribute('href'),'/privacy')
  assert.deepEqual(await page.locator('.primary').evaluate(b=>[getComputedStyle(b).backgroundColor,getComputedStyle(b).color]),['rgb(255, 255, 0)','rgb(0, 0, 0)'])
  await page.emulateMedia({colorScheme:'light'})
  await page.waitForSelector('html[data-mode=light]')
  await page.setViewportSize({width:360,height:820})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  Object.assign(appearance,{logo:'/images/brand.svg',illustration:'/images/panel.svg'})
  await open()
  await page.locator('.brand img').waitFor()
  await page.locator('header>img').waitFor()
  Object.assign(appearance,{logo:'none',illustration:'none',privacy:''})
  await open()
  assert.equal(await page.locator('header :is(img,svg,canvas):visible,footer:visible').count(),0)
  await page.unroute(url)
  await page.unroute(origin+'/images/*')
  console.log('Hosted layouts, images, system colors, provider order and footer passed')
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
  const keyPath=path.join(directory,'signer.pem')
  if(openid) {
    config.openidProvider=true
    config.oauthClients[0].accessTokens={strategy:'jwt',audience:'https://api.example.org'}
    execFileSync(process.execPath,[path.join(__dirname,'oidc-keygen.mjs'),keyPath])
  }
  fs.writeFileSync(path.join(directory,'test.json'),JSON.stringify(config))
  const server = spawn(path.resolve(__dirname,'../../bin/oath'),['serve','--config','test.json'],{
    cwd:directory,stdio:'inherit',env:{...process.env,OATH_OIDC_KEY_FILE:keyPath,OATH_MFA_KEY:randomBytes(32).toString('hex'),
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
    await checkAppearance(page,origin)
    await page.goto(origin+'/auth')
    await heading('Welcome back')
    assert.ok(await page.locator('#keyhole').isVisible())
    assert.ok(!await page.locator('canvas').isVisible())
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
