// Server-side migration surface for the Blood Oath OpenAuth adapter.
import { createHash, randomBytes } from "node:crypto";
import { publicKeys, verifiedBody } from "./access.js";
import { OAuthError, origin, request } from "./oauth.js";
import type { Subject, SubjectSchema } from "./subject.js";

export type ClientInput = { issuer?: string; clientID: string };
export type Tokens = { access: string; refresh: string; expiresIn: number };
type Failure = { err: Error };
type Success = { err: false; tokens: Tokens };
type Verified<S extends SubjectSchema> = { err?: undefined; aud: string; subject: Subject<S>; tokens?: Tokens };
const failure = (): Failure => ({ err: new OAuthError() });

export function createClient(input: ClientInput) {
  const issuer = input.issuer ?? process.env.OPENAUTH_ISSUER;
  const id = input.clientID;
  if (!issuer || typeof id !== "string" || !/^[a-zA-Z0-9._~-]{1,128}$/.test(id)) throw new OAuthError();
  origin(issuer);
  const send = (path: string, form?: Record<string, string>) => request(issuer, id, path, form);
  let keys: ReturnType<typeof publicKeys> | undefined;
  let expires = 0;
  let retry = 0;
  let loading: Promise<void> | undefined;

  async function load() {
    const doc = await send("/.well-known/oauth-authorization-server");
    if (doc.issuer !== issuer || doc.jwks_uri !== issuer + "/.well-known/jwks.json") throw new OAuthError();
    keys = publicKeys(JSON.stringify(await send("/.well-known/jwks.json")));
    expires = Date.now() + 60000;
  }

  async function claims(token: string) {
    let body = keys && Date.now() < expires ? verifiedBody(keys, token, "JWT") : null;
    if (!body) {
      if (!loading && Date.now() >= retry) {
        retry = Date.now() + 5000;
        loading = load().finally(() => { loading = undefined; });
      }
      if (!loading) throw new OAuthError();
      await loading;
      body = verifiedBody(keys!, token, "JWT");
    }
    if (!body) throw new OAuthError();
    const data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(Buffer.from(body, "base64url")));
    if (data.iss !== issuer || data.aud !== id || data.mode !== "access" ||
        typeof data.type !== "string" || typeof data.sub !== "string" || !data.sub ||
        typeof data.jti !== "string" || !data.jti || !data.properties ||
        typeof data.properties !== "object" || Array.isArray(data.properties) ||
        !Number.isSafeInteger(data.iat) || !Number.isSafeInteger(data.exp) || data.iat < 0 ||
        data.iat > Date.now()/1000 || data.exp <= data.iat || data.exp - data.iat > 300 ||
        data.nbf !== undefined) throw new OAuthError();
    return data;
  }

  async function tokens(form: Record<string, string>): Promise<Success | Failure> {
    try {
      const { access_token: access, refresh_token: refresh, expires_in: expiresIn, token_type } = await send("/token", form);
      if (token_type !== "Bearer" || typeof access !== "string" || !access || access.length > 3500 ||
          typeof refresh !== "string" || !/^oath_rt_[a-f0-9]{64}$/.test(refresh) ||
          typeof expiresIn !== "number" || !Number.isInteger(expiresIn) || expiresIn < 1 || expiresIn > 300) return failure();
      return { err: false, tokens: { access, refresh, expiresIn } };
    } catch { return failure(); }
  }

  async function refresh(token: string, options?: { access?: string }): Promise<Failure | { err: false; tokens?: Tokens }> {
    if (!/^oath_rt_[a-f0-9]{64}$/.test(token)) return failure();
    if (options?.access) {
      try {
        if ((await claims(options.access)).exp > Date.now()/1000 + 30) return { err: false };
      } catch { return failure(); }
    }
    return tokens({ grant_type: "refresh_token", refresh_token: token });
  }

  async function verify<S extends SubjectSchema>(subjects: S, token: string, options?: {refresh?: string}): Promise<Verified<S> | Failure> {
    try {
      const data = await claims(token);
      if (!Object.hasOwn(subjects, data.type)) return failure();
      if (data.exp <= Date.now()/1000) {
        if (!options?.refresh) return failure();
        const result = await refresh(options.refresh);
        if (result.err || !result.tokens) return failure();
        const next = await verify(subjects, result.tokens.access);
        if (next.err) return next;
        return { ...next, tokens: result.tokens };
      }
      const validated = await subjects[data.type]!["~standard"].validate(data.properties);
      if (validated.issues) return failure();
      return { aud: id, subject: { type: data.type, properties: validated.value } as Subject<S> };
    } catch { return failure(); }
  }

  return {
    async authorize(redirectURI: string, response: "code", opts?: { pkce?: boolean; provider?: string }) {
      if (response !== "code" || opts?.pkce === false) throw new OAuthError();
      const uri = new URL(redirectURI);
      origin(uri.origin);
      if (uri.username || uri.password || uri.href !== redirectURI || /[?#]/.test(redirectURI)) throw new OAuthError();
      const challenge = { state: randomBytes(32).toString("hex"), verifier: randomBytes(64).toString("base64url") };
      const query = new URLSearchParams({ client_id: id, redirect_uri: redirectURI, response_type: response,
        state: challenge.state, code_challenge_method: "S256",
        code_challenge: createHash("sha256").update(challenge.verifier).digest("base64url") });
      if (opts?.provider) query.set("provider", opts.provider);
      return { url: issuer + "/authorize?" + query, challenge };
    },
    async exchange(code: string, redirectURI: string, verifier?: string) {
      if (!verifier || !/^[a-f0-9]{64}$/.test(code)) return failure();
      return tokens({ grant_type: "authorization_code", code, redirect_uri: redirectURI, code_verifier: verifier });
    },
    refresh, verify,
  };
}
export type Client = ReturnType<typeof createClient>;
