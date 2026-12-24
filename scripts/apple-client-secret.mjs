// Generate a short-lived client secret locally. Keep the .p8 key off the server.
import { createPrivateKey, sign } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

function encode(value) {
  return Buffer.from(JSON.stringify(value)).toString('base64url');
}

export function clientSecret({ team, keyID, clientID, key }) {
  if (!/^[A-Z0-9]{10}$/.test(team ?? '') || !/^[A-Z0-9]{10}$/.test(keyID ?? '') ||
      !/^[a-zA-Z0-9.-]+$/.test(clientID ?? '')) {
    throw new Error('Expected Apple Team ID, Key ID and Services ID');
  }
  const privateKey = createPrivateKey(key);
  if (privateKey.asymmetricKeyType !== 'ec' || privateKey.asymmetricKeyDetails.namedCurve !== 'prime256v1') {
    throw new Error('Expected an Apple P-256 signing key');
  }
  const iat = Math.floor(Date.now() / 1000);
  const header = encode({ alg: 'ES256', kid: keyID });
  const claims = encode({ iss: team, sub: clientID, aud: 'https://appleid.apple.com', iat, exp: iat + 30 * 86400 });
  const input = header + '.' + claims;
  const signature = sign('sha256', Buffer.from(input), { key: privateKey, dsaEncoding: 'ieee-p1363' });
  return input + '.' + signature.toString('base64url');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { APPLE_TEAM_ID: team, APPLE_KEY_ID: keyID, APPLE_CLIENT_ID: clientID, APPLE_KEY_FILE: file } = process.env;
  if (process.stdout.isTTY) throw new Error('Capture the client secret with command substitution');
  if (!file) throw new Error('Set APPLE_KEY_FILE to the signing key path');
  process.stdout.write(clientSecret({ team, keyID, clientID, key: readFileSync(file) }));
}
