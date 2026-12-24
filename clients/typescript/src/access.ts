import { createPublicKey, verify, type KeyObject } from "node:crypto";

export interface AccessRequirements {
  issuer: string;
  audience: string;
  clientId: string;
}

export type Attributes = Record<string, boolean | number | string>;

export function attributes(value: unknown): Attributes {
  if (!value || typeof value !== "object" || Array.isArray(value) || Object.keys(value).length > 32) throw new Error("Invalid attributes");
  for (const [key, v] of Object.entries(value)) {
    if (!/^[A-Za-z][A-Za-z0-9_]{0,63}\.[A-Za-z][A-Za-z0-9_]{0,63}$/.test(key) ||
        !(typeof v === "boolean" || Number.isSafeInteger(v) || (typeof v === "string" && Buffer.byteLength(v) <= 512))) throw new Error("Invalid field");
  }
  return value as Attributes;
}

export interface AccessClaims {
  oath_attributes?: Attributes;
  iss: string;
  aud: string;
  client_id: string;
  sub: string;
  scope: string;
  jti: string;
  iat: number;
  exp: number;
}

const identifier = /^[A-Za-z0-9._~-]{1,128}$/;
const decoder = new TextDecoder("utf-8", { fatal: true });

function bytes(value: string): Buffer {
  const data = Buffer.from(value, "base64url");
  if (!data.length || data.toString("base64url") !== value) throw new Error("Invalid base64url");
  return data;
}

function object(part: string, count: number) {
  const text = decoder.decode(bytes(part));
  const value = JSON.parse(text);
  // Count members before and after parsing, including the optional flat field map.
  const extended = count === 8 && Object.hasOwn(value, "oath_attributes");
  const nested = extended ? Object.keys(attributes(value.oath_attributes)).length : 0;
  if (extended) count++;
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      Object.keys(value).length !== count ||
      text.replace(/"(?:[^"\\]|\\.)*"/g, "").split(":").length !== count + nested + 1) throw new Error("Invalid JWT object");
  return value as Record<string, unknown>;
}

/** Offline only. Replace the verifier on key rotation. Revocation requires a live lookup. */
export class AccessVerifier {
  readonly #keys: Map<string, KeyObject>;
  readonly #expected: AccessRequirements;

  constructor(jwks: string, expected: AccessRequirements) {
    for (const value of [expected.issuer, expected.audience]) {
      const url = new URL(value);
      if (url.origin !== value || !(url.protocol === "https:" ||
          (url.protocol === "http:" && url.hostname === "localhost"))) throw new TypeError("Invalid origin");
    }
    if (typeof expected.clientId !== "string" || !identifier.test(expected.clientId)) throw new TypeError("Invalid client ID");
    this.#expected = { ...expected };
    this.#keys = publicKeys(jwks);
  }

  verify(token: string): AccessClaims | null {
    if (typeof token !== "string" || token.length > 3500) return null;
    try {
      const body = verifiedBody(this.#keys, token, "at+jwt");
      if (!body) return null;
      const { iss, aud, client_id, sub, jti, scope, iat, exp, oath_attributes } = object(body, 8);
      const now = Math.floor(Date.now() / 1000);
      if (iss !== this.#expected.issuer || aud !== this.#expected.audience || client_id !== this.#expected.clientId ||
          typeof sub !== "string" || !sub || typeof jti !== "string" || !jti || typeof scope !== "string" || !scope ||
          typeof iat !== "number" || typeof exp !== "number" || !Number.isSafeInteger(iat) || !Number.isSafeInteger(exp) ||
          iat < 0 || iat > now || exp <= now || exp - iat > 300) return null;
      const result = { iss, aud, client_id, sub, jti, scope, iat, exp };
      if (oath_attributes === undefined) return result;
      return scope.endsWith(" oath:attributes") ? { ...result, oath_attributes: attributes(oath_attributes) } : null;
    } catch {
      return null;
    }
  }
}

export function publicKeys(jwks: string) {
  const result = new Map<string, KeyObject>();
  const { keys } = JSON.parse(jwks);
  if (!Array.isArray(keys) || keys.length < 1 || keys.length > 8) throw new TypeError("Invalid JWKS");
  const seen = new Set<string>();
  for (const key of keys) {
    const { kid, kty, alg, use, n, e } = key;
    if (Object.keys(key).length !== 6 || typeof kid !== "string" || !identifier.test(kid) ||
        result.has(kid) || kty !== "RSA" || alg !== "RS256" || use !== "sig" ||
        e !== "AQAB" || typeof n !== "string" || seen.has(n)) throw new TypeError("Invalid JWK");
    const modulus = bytes(n);
    if (modulus.length < 256 || modulus.length > 512 || modulus[0]! < 128 ||
        !(modulus.at(-1)! & 1)) throw new TypeError("Invalid modulus");
    seen.add(n);
    result.set(kid, createPublicKey({ key: { kty, n, e }, format: "jwk" }));
  }
  return result;
}

export function verifiedBody(keys: Map<string, KeyObject>, token: string, expectedType: "at+jwt" | "JWT") {
  if (typeof token !== "string" || token.length > 3500) return null;
  const parts = token.split(".");
  const [head, body, signature] = parts;
  if (parts.length !== 3 || !head || !body || !signature) return null;
  const { typ, alg, kid } = object(head, 3);
  if (typ !== expectedType || alg !== "RS256" || typeof kid !== "string") return null;
  const key = keys.get(kid);
  if (!key || !verify("sha256", Buffer.from(head + "." + body), key, bytes(signature))) return null;
  return body;
}
