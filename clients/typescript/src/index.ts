import type { AccessClaims, AccessVerifier } from "./access.js";
import { get as httpGet, type IncomingMessage, type ServerResponse } from "node:http";
import { get as httpsGet } from "node:https";

export interface Session {
  user: { id: string; email: string; name: string };
  /** UTC Unix seconds. */
  expires_at: number;
}

export interface OathOptions {
  /** Trusted public origin configured on the Oath server. */
  origin: string;
  /** Optional direct connection origin, for example http://127.0.0.1:8787. */
  endpoint?: string;
  /** Total deadline including the response body. Defaults to 3000 ms. */
  timeoutMs?: number;
}

export class OathUnavailable extends Error {
  constructor() {
    super("Session validation unavailable");
    this.name = "OathUnavailable";
  }
}

function trustedOrigin(value: string, internal: boolean): URL {
  const url = new URL(value);
  const local = url.hostname === "localhost" ||
    (internal && ["127.0.0.1", "[::1]"].includes(url.hostname));
  if (value !== url.origin || !(url.protocol === "https:" || (local && url.protocol === "http:"))) {
    throw new TypeError("Expected a canonical HTTPS or local origin without a trailing slash");
  }
  return url;
}

function sessionCookie(header: string): string | null {
  let token: string | undefined;
  for (const part of header.split(";")) {
    const field = part.trim();
    const eq = field.indexOf("=");
    if ((eq < 0 ? field : field.slice(0, eq)).trim() !== "__Host-oath") continue;
    if (token !== undefined || !/^__Host-oath=[a-f0-9]{64}$/.test(field)) return null;
    token = field;
  }
  return token ?? null;
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function decode(value: unknown): Session | null {
  if (value === null) return null;
  if (!record(value) || !record(value.user)) throw new OathUnavailable();
  const { id, name, email } = value.user;
  const expires = value.expires_at;
  if (typeof id !== "string" || !/^[a-f0-9]{32}$/.test(id) ||
      typeof name !== "string" || !name.trim() || [...name].length > 128 ||
      typeof email !== "string" || [...email].length > 254 || !/^[^@\s]+@[^@\s]+$/.test(email) ||
      typeof expires !== "number" || !Number.isSafeInteger(expires) || expires <= 0) {
    throw new OathUnavailable();
  }
  if (expires <= Math.floor(Date.now() / 1000)) return null;
  // Never expose unrecognized upstream fields to the application.
  return { user: { id, email, name }, expires_at: expires };
}

async function readSession(response: IncomingMessage): Promise<Session | null> {
  const type = response.headers["content-type"]?.split(";")[0]?.trim().toLowerCase();
  if (response.statusCode !== 200 || type !== "application/json") {
    response.destroy();
    throw new OathUnavailable();
  }
  const chunks: Buffer[] = [];
  let length = 0;
  for await (const chunk of response) {
    length += chunk.length;
    if (length > 16384) throw new OathUnavailable();
    chunks.push(chunk);
  }
  const body = new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks));
  return decode(JSON.parse(body));
}

/** Server-side client. Use one instance across requests. Results are never cached. */
export class OathClient {
  readonly #url: URL;
  readonly #host: string;
  readonly #timeout: number;

  constructor(options: OathOptions) {
    this.#host = trustedOrigin(options.origin, false).host;
    const endpoint = trustedOrigin(options.endpoint ?? options.origin, true);
    this.#url = new URL("/api/auth/get-session", endpoint);
    this.#timeout = options.timeoutMs ?? 3000;
    if (!Number.isInteger(this.#timeout) || this.#timeout < 1 || this.#timeout > 2147483647) {
      throw new RangeError("Invalid timeoutMs");
    }
  }

  /** Pass the incoming Cookie header. Anonymous requests return null. Failures throw OathUnavailable. */
  async getSession(cookieHeader?: string | null): Promise<Session | null> {
    const cookie = sessionCookie(cookieHeader ?? "");
    if (!cookie) return null;
    const get = this.#url.protocol === "https:" ? httpsGet : httpGet;
    try {
      return await new Promise<Session | null>((resolve, reject) => {
        const request = get(this.#url, {
          headers: { Host: this.#host, Cookie: cookie, Accept: "application/json", "Cache-Control": "no-store" },
          signal: AbortSignal.timeout(this.#timeout),
        }, response => resolve(readSession(response)));
        request.on("error", reject);
      });
    } catch {
      // A transport error may contain request headers or upstream response bytes.
      throw new OathUnavailable();
    }
  }
}

export { AccessVerifier, type AccessClaims, type Attributes, type AccessRequirements } from "./access.js";
export { OAuthClient, OAuthError, createClient, type OAuthOptions, type Tokens, type Profile } from "./oauth.js";


/** Protect a Node handler with one JWT bearer credential. Cookies are ignored. */
export function requireAccess(verifier: AccessVerifier,
  next: (request: IncomingMessage, response: ServerResponse, claims: AccessClaims) => void) {
  return (request: IncomingMessage, response: ServerResponse) => {
    response.setHeader("Cache-Control", "no-store");
    const values = request.headersDistinct.authorization;
    const token = values?.length === 1 && /^Bearer /i.test(values[0]!) ? values[0]!.slice(7) : "";
    const claims = verifier.verify(token);
    if (!claims) {
      response.writeHead(401, { "WWW-Authenticate": "Bearer" });
      response.end();
      return;
    }
    next(request, response, claims);
  };
}
