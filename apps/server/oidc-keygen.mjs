// Operator utility. Write a new PEM and matching public key set without overwriting files.
import { createHash, generateKeyPairSync } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'

const [file, ...previous] = process.argv.slice(2)
if (!file || previous.length > 7) {
  throw Error('Usage: node apps/server/oidc-keygen.mjs NEW.pem [OLD.pem.jwks.json ...]')
}
const retained = previous.map(path => {
  const { keys } = JSON.parse(readFileSync(path, 'utf8'))
  const { kty, kid, alg, use, n, e } = keys[0]
  if (kty !== 'RSA' || alg !== 'RS256' || use !== 'sig' || !kid || !n || e !== 'AQAB') {
    throw Error('Expected a public RS256 signing key')
  }
  return { kty, kid, alg, use, n, e }
})
if (new Set(retained.map(key => key.kid)).size !== retained.length) throw Error('Duplicate previous key')
const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 3072 })
const { kty, n, e } = publicKey.export({ format: 'jwk' })
const kid = createHash('sha256').update(JSON.stringify({ e, kty, n })).digest('base64url')
const keys = [{ kty, kid, alg: 'RS256', use: 'sig', n, e }, ...retained]
writeFileSync(file, privateKey.export({ type: 'pkcs8', format: 'pem' }), { flag: 'wx', mode: 0o600 })
writeFileSync(file + '.jwks.json', JSON.stringify({ keys }, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
console.log('Created signing key', kid)
