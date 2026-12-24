import { createHash, randomBytes } from "node:crypto";
import { AccessVerifier, attributes, type Attributes, type AccessClaims } from "./access.js";

export interface OAuthOptions {
  issuer: string;
  clientId: string;
  redirectUri: string;
  /** Set for JWT registrations only. */
  audience?: string;
  attributes?: boolean;
}

export interface Tokens {
  access_token: string;
  refresh_token: string;
  token_type: "Bearer";
  expires_in: number;
  scope: "profile" | "profile oath:attributes";
}

export interface Profile { oath_attributes?: Attributes; iss: string; client_id: string; sub: string; name: string }

export class OAuthError extends Error {
  constructor() { super("Blood Oath OAuth request failed"); }
}

const refreshPattern = /^oath_rt_[a-f0-9]{64}$/;
const opaque = /^oath_at_[a-f0-9]{64}$/;
const jwt = /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;

export function origin(value: string) {
  const url = new URL(value);
  if (url.origin !== value || !(url.protocol === "https:" ||
      (url.protocol === "http:" && url.hostname === "localhost"))) throw new OAuthError();
}

export async function request(issuer: string, clientId: string, path: string, form?: Record<string, string>, token?: string): Promise<Record<string, unknown>> {
  try {
    const headers = new Headers({ Accept: "application/json", "Cache-Control": "no-store" });
    if (token) headers.set("Authorization", "Bearer " + token);
    const response = await fetch(issuer + path, {
      headers, redirect: "error", signal: AbortSignal.timeout(3000), cache: "no-store",
      ...(form && { method: "POST", body: new URLSearchParams({ ...form, client_id: clientId }) }),
    });
    if (response.status !== 200 || path === "/oauth/revoke" ||
        response.headers.get("content-type")?.split(";")[0] !== "application/json" || !response.body) {
      await response.body?.cancel();
      if (response.status === 200 && path === "/oauth/revoke") return {};
      throw new OAuthError();
    }
    const reader = response.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if ((size += value.length) > 65536) { await reader.cancel(); throw new OAuthError(); }
      chunks.push(value);
    }
    const data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks)));
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new OAuthError();
    return data;
  } catch { throw new OAuthError(); }
}

export class OAuthClient {
  readonly #options: OAuthOptions;
  #keys?: AccessVerifier;
  #expires = 0;
  #retry = 0;
  #loading: Promise<void> | undefined;

  constructor(options: OAuthOptions) {
    origin(options.issuer);
    if (options.audience !== undefined) origin(options.audience);
    const url = new URL(options.redirectUri);
    origin(url.origin);
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(options.clientId) || url.username || url.password ||
        url.href !== options.redirectUri || /[?#]/.test(options.redirectUri)) throw new OAuthError();
    this.#options = { ...options };
  }

  /** Keep the returned exchange function in the initiating user's server-side session. */
  authorize() {
    const { issuer, clientId, redirectUri } = this.#options;
    const state = randomBytes(32).toString("hex");
    const verifier = randomBytes(32).toString("hex");
    const challenge = createHash("sha256").update(verifier).digest("base64url");
    const query = new URLSearchParams({ client_id: clientId, redirect_uri: redirectUri,
      response_type: "code", scope: this.#scope(), state, code_challenge: challenge, code_challenge_method: "S256" });
    const until = Date.now() + 600_000;
    let used = false;
    return {
      url: issuer + "/oauth/authorize?" + query,
      exchange: async (callback: string): Promise<Tokens> => {
        if (used || Date.now() >= until || !callback.startsWith(redirectUri + "?") || callback.includes("#")) throw new OAuthError();
        const p = new URLSearchParams(callback.slice(redirectUri.length + 1));
        const code = p.get("code");
        if (p.size !== 3 || p.get("state") !== state || p.get("iss") !== issuer ||
            !code || !/^[a-f0-9]{64}$/.test(code)) throw new OAuthError();
        used = true;
        return this.#tokens({ grant_type: "authorization_code", code, code_verifier: verifier, redirect_uri: redirectUri });
      },
    };
  }

  #request(path: string, form?: Record<string, string>, token?: string) {
    return request(this.#options.issuer, this.#options.clientId, path, form, token);
  }

  #scope() { return this.#options.attributes ? "profile oath:attributes" : "profile"; }

  async #tokens(form: Record<string, string>): Promise<Tokens> {
    const { access_token, refresh_token, token_type, expires_in, scope } = await this.#request("/oauth/token", form);
    if (typeof access_token !== "string" || !this.#access(access_token) || typeof refresh_token !== "string" ||
        !refreshPattern.test(refresh_token) || token_type !== "Bearer" || scope !== this.#scope() ||
        typeof expires_in !== "number" || !Number.isInteger(expires_in) || expires_in < 1 || expires_in > 300) throw new OAuthError();
    return { access_token, refresh_token, token_type, expires_in, scope: this.#scope() };
  }

  #access(token: string) {
    return token.length <= 3500 && (this.#options.audience ? jwt : opaque).test(token);
  }

  async refresh(token: string): Promise<Tokens> {
    if (!refreshPattern.test(token)) throw new OAuthError();
    return this.#tokens({ grant_type: "refresh_token", refresh_token: token });
  }

  async revoke(token: string): Promise<void> {
    if (!refreshPattern.test(token) && !this.#access(token)) throw new OAuthError();
    await this.#request("/oauth/revoke", { token });
  }

  async profile(token: string): Promise<Profile> {
    if (!this.#access(token)) throw new OAuthError();
    const { iss, client_id, sub, name, oath_attributes } = await this.#request("/oauth/profile", undefined, token);
    if (iss !== this.#options.issuer || client_id !== this.#options.clientId ||
        typeof sub !== "string" || !sub || typeof name !== "string" || !name) throw new OAuthError();
    if (this.#options.attributes) return { iss, client_id, sub, name, oath_attributes: attributes(oath_attributes) };
    return { iss, client_id, sub, name };
  }

  async #load() {
    const { issuer, clientId, audience } = this.#options;
    const discovery = await this.#request("/.well-known/openid-configuration");
    if (!audience || discovery.issuer !== issuer || discovery.jwks_uri !== issuer + "/oauth/jwks") throw new OAuthError();
    const keys = await this.#request("/oauth/jwks");
    this.#keys = new AccessVerifier(JSON.stringify(keys), { issuer, clientId, audience });
    this.#expires = Date.now() + 60_000;
  }

  async verify(token: string): Promise<AccessClaims | null> {
    if (!this.#options.audience || !this.#access(token)) return null;
    const now = Date.now();
    const valid = this.#keys && now < this.#expires;
    if (valid) {
      const claims = this.#keys!.verify(token);
      if (claims || now < this.#retry) return claims;
    }
    if (!this.#loading) {
      if (now < this.#retry) throw new OAuthError();
      this.#retry = now + 5000;
      this.#loading = this.#load().finally(() => { this.#loading = undefined; });
    }
    try { await this.#loading; } catch { throw new OAuthError(); }
    return this.#keys!.verify(token);
  }
}

export function createClient(options: OAuthOptions) { return new OAuthClient(options); }
