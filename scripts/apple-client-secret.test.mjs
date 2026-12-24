import assert from 'node:assert/strict';
import { generateKeyPairSync, verify } from 'node:crypto';
import test from 'node:test';
import { clientSecret } from './apple-client-secret.mjs';

function fixture(namedCurve) {
  const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve });
  const key = privateKey.export({ type: 'pkcs8', format: 'pem' });
  return { publicKey, key };
}

const ids = { team: 'TEAM123456', keyID: 'KEY1234567', clientID: 'org.example.web' };

test('Apple secret carries the Services ID and a 30-day ES256 signature', () => {
  const { publicKey, key } = fixture('prime256v1');
  const [header, payload, signature] = clientSecret({ ...ids, key }).split('.');
  const decode = part => JSON.parse(Buffer.from(part, 'base64url'));
  assert.deepEqual(decode(header), { alg: 'ES256', kid: ids.keyID });
  const claims = decode(payload);
  assert.equal(claims.iss, ids.team);
  assert.equal(claims.sub, ids.clientID);
  assert.equal(claims.aud, 'https://appleid.apple.com');
  assert.equal(claims.exp - claims.iat, 30 * 86400);
  assert.ok(verify('sha256', Buffer.from(header + '.' + payload),
    { key: publicKey, dsaEncoding: 'ieee-p1363' }, Buffer.from(signature, 'base64url')));
});

test('Apple helper rejects the wrong curve and missing identifiers', () => {
  const { key } = fixture('secp384r1');
  assert.throws(() => clientSecret({ ...ids, key }), /P-256/);
  assert.throws(() => clientSecret({ ...ids, key, team: '' }), /Team ID/);
});
