// Integration fixture only. Simulate the resource owner using a disposable local account.
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import {
  discoverOAuthProtectedResourceMetadata, discoverAuthorizationServerMetadata,
  extractWWWAuthenticateParams, startAuthorization, exchangeAuthorization, refreshAuthorization
} from '@modelcontextprotocol/sdk/client/auth.js'

const origin = 'http://localhost:14321'
const resource = new URL('/mcp', origin)
const redirectUri = 'http://localhost:14322/callback'
const clientInformation = { client_id: 'local-tools' }
const post = (url, data, headers = {}) => fetch(url, {
  method: 'POST', redirect: 'error', headers: { 'Content-Type': 'application/json', ...headers },
  body: JSON.stringify(data)
})
const call = { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'account_id', arguments: {} } }
const bearer = token => ({ Authorization: 'Bearer ' + token })
const first = await post(resource, call)
assert.equal(first.status, 401)
const challenge = extractWWWAuthenticateParams(first)
assert.equal(challenge.scope, 'mcp:list')
assert.equal(challenge.resourceMetadataUrl.href, origin + '/.well-known/oauth-protected-resource/mcp')
const prm = await discoverOAuthProtectedResourceMetadata(resource, challenge)
assert.equal(prm.resource, resource.href)
assert.deepEqual(prm.scopes_supported, ['mcp:list'])
assert.deepEqual(await discoverOAuthProtectedResourceMetadata(resource), prm)
assert.equal((await post(resource, call, { Origin: 'https://other.example.org' })).status, 403)
assert.equal((await post(resource + '?access_token=ignored', call)).status, 400)
assert.equal((await post(resource, call, bearer('invalid'))).status, 401)
assert.deepEqual(prm.authorization_servers, [origin])
const metadata = await discoverAuthorizationServerMetadata(origin)
assert.equal(metadata.issuer, origin)
assert.equal(metadata.authorization_endpoint, origin + '/oauth/authorize')
assert.equal(metadata.token_endpoint, origin + '/oauth/token')
assert.ok(metadata.code_challenge_methods_supported.includes('S256'))
assert.equal(metadata.authorization_response_iss_parameter_supported, true)

const signup = await post(origin + '/api/auth/sign-up/email', {
  name: 'Ada', email: randomUUID() + '@example.org', password: randomUUID()
}, { Origin: origin })
assert.equal(signup.status, 200)
const cookie = signup.headers.get('set-cookie').split(';')[0]
const { user } = await signup.json()
const options = { metadata, clientInformation, resource, redirectUri }
async function authorize(scope) {
  const state = randomUUID()
  const { authorizationUrl, codeVerifier } = await startAuthorization(origin, {
    ...options, redirectUrl: redirectUri, state, scope
  })
  assert.equal(authorizationUrl.searchParams.get('resource'), resource.href)
  for (const [key, value] of [['resource', origin], ['redirect_uri', redirectUri + '/'], ['code_challenge_method', 'plain'], ['scope', 'profile']]) {
    const bad = new URL(authorizationUrl)
    bad.searchParams.set(key, value)
    assert.equal((await fetch(bad, { redirect: 'manual' })).status, 400)
  }
  const page = await fetch(authorizationUrl, { redirect: 'manual' })
  assert.equal(page.status, 303)
  const query = new URLSearchParams(new URL(page.headers.get('location'), origin).hash.slice(1)).get('oauth')
  assert.equal(query, authorizationUrl.search.slice(1))
  async function decide(decision, audience) {
    const res = await post(origin + '/oauth/consent', { query, user: user.id, decision, audience }, { Cookie: cookie, Origin: origin })
    assert.equal(res.status, 200)
    return res.json()
  }
  const preview = await decide('preview')
  assert.equal(preview.scope, scope)
  assert.equal(preview.audience, resource.href)
  const callback = new URL((await decide('approve', preview.audience)).url)
  assert.equal(callback.origin + callback.pathname, redirectUri)
  for (const [key, expected] of [['state', state], ['iss', metadata.issuer]]) {
    assert.deepEqual(callback.searchParams.getAll(key), [expected])
  }
  const authorizationCode = callback.searchParams.get('code')
  assert.ok(authorizationCode)
  const exchange = { ...options, authorizationCode, codeVerifier }
  await assert.rejects(exchangeAuthorization(origin, { ...exchange, resource: new URL('/other', origin) }), /InvalidTargetError/)
  await assert.rejects(exchangeAuthorization(origin, { ...exchange, codeVerifier: 'x'.repeat(64) }), /InvalidGrantError/)
  return exchangeAuthorization(origin, exchange)
}

async function connect(tokens) {
  const client = new Client({ name: 'oath-test', version: '1' })
  await client.connect(new StreamableHTTPClientTransport(resource, {
    requestInit: { headers: bearer(tokens.access_token) }
  }))
  assert.equal((await client.listTools()).tools[0].name, 'account_id')
  return client
}

const basic = await authorize(challenge.scope)
const limited = await connect(basic)
await limited.close()
const denied = await post(resource, call, bearer(basic.access_token))
assert.equal(denied.status, 403)
const upgrade = extractWWWAuthenticateParams(denied)
assert.equal(upgrade.error, 'insufficient_scope')
assert.equal(upgrade.scope, 'mcp:list mcp:account')
const scopes = [...new Set([...basic.scope.split(' '), ...upgrade.scope.split(' ')])]
const elevated = await authorize(scopes.join(' '))
const refresh = { ...options, refreshToken: elevated.refresh_token }
await assert.rejects(refreshAuthorization(origin, { ...refresh, resource: undefined }), /InvalidTargetError/)
const rotated = await refreshAuthorization(origin, refresh)
assert.equal((await post(resource, call, bearer(elevated.access_token))).status, 401)
assert.equal((await fetch(origin + '/oauth/profile', { headers: bearer(rotated.access_token) })).status, 401)
const client = await connect(rotated)
assert.equal((await client.callTool(call.params)).content[0].text, user.id)
await client.close()
await assert.rejects(refreshAuthorization(origin, refresh), /InvalidGrantError/)
assert.equal((await post(resource, call, bearer(rotated.access_token))).status, 401)
console.log('Passed discovery, PKCE, consent, tools/list, step-up, tools/call, rotation and replay checks')
