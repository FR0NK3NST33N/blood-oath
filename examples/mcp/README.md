# Protect a Blood MCP tool with OAuth

This loopback example runs a resource server and a public-client authorization server in one Blood process. A client can list tools with `mcp:list`. Calling `account_id` also requires `mcp:account`. The tool returns only the signed-in user's ID. The client never supplies a target user.

## Run and verify

Use Blood 0.0.20 and Node 24. From the repository root, start the server in one terminal.

```sh
blood run mcptools.main
```

In another terminal, inspect the unauthenticated response and run the SDK check.

```sh
curl -i -X POST http://localhost:14321/mcp
curl -s http://localhost:14321/.well-known/oauth-protected-resource/mcp
curl -s http://localhost:14321/.well-known/oauth-authorization-server
cd examples/mcp
npm ci --ignore-scripts
npm test
```

Expect HTTP 401 with a Bearer challenge, then two JSON documents. The test prints a pass message after discovery, PKCE, consent, tool listing, step-up, a tool call, rotation and replay checks. It also checks wrong resource, redirect, scope, verifier, origin and profile access. Restart the server to clear the in-memory SQLite database and rate limits. Use disposable credentials only.

[verify.mjs](verify.mjs) uses the official TypeScript SDK 1.32.3 OAuth helpers and Streamable HTTP client. It simulates the browser with a temporary signup and direct consent requests, reads the callback URL without navigating to it, and handles the 403 explicitly. It does not test browser interaction or automatic SDK reauthorization. Never automate approval for users.

## Connect your own client

Use an HTTP client that supports pre-registration and a fixed callback. These are configuration values, not a universal client config format.

| Setting | Value |
| --- | --- |
| Transport and endpoint | Streamable HTTP at `http://localhost:14321/mcp` |
| Expected issuer | `http://localhost:14321` |
| Public client ID | `local-tools` |
| Redirect URI | `http://localhost:14322/callback` |
| Token authentication | `none`, no secret |
| Initial scope | `mcp:list` |
| Resource on authorization, exchange and refresh | `http://localhost:14321/mcp` |

Start the client's loopback callback listener before opening the authorization URL. Sign up or sign in on the hosted page, check the audience and permissions, then approve. If your client chooses a different fixed callback, edit the registration in [main.blood](main.blood) and restart. Clients requiring dynamic registration or arbitrary callback ports cannot use this fixture unchanged.

1. Discover the issuer through the 401 challenge or the path-specific metadata URL. Pin the expected resource, issuer and endpoints for this fixture. Require S256 in the issuer metadata.
2. Generate fresh state and a PKCE verifier per attempt. Save them with the validated issuer. Check the callback destination, state and exact issuer before exchanging the code. Send the same redirect URI on exchange.
3. Send the access token in the Authorization header on every MCP request. Never send the session cookie or a token in the URL. On 403 with `insufficient_scope`, combine prior permissions with the challenge and ask again. Retry once after approval. Stop on denial.
4. Store rotated refresh tokens securely and replace the old pair atomically. The example intentionally reuses a spent refresh token at the end to verify that access stops.

## Adapt the server

Read [the authorization comparison](../../docs/mcp.md) and [resource registration guide](../../docs/issuer.md#bind-opaque-grants-to-one-resource). In [main.blood](main.blood), change the issuer, resource, Host, allowed Origin and callback together. Keep the issuer's native `/oauth/*` routes. The example owns the metadata routes and leaves OpenAuth disabled. Both modes would otherwise claim the same discovery URL.

Authenticate before dispatch. Check every permission required for the operation, then enforce application ownership using the grant. Scope checks alone cannot decide whether a user owns a record. Keep the resource URI in trusted configuration and never derive it from Host. The online lookup requires shared Oath storage. A separate service needs a trusted validation design.

This is a small stateless JSON subset using MCP 2025-11-25. It supports initialize, notifications, ping, list and call, with no SSE, resumability or general JSON-RPC validation. HTTP on loopback is a development exception. For deployment use HTTPS, strict origin and host checks, traffic limits, durable storage, redacted logs and a reviewed OAuth implementation. Blood 0.0.20 crypto and TLS are unaudited.
