# Blood Oath for ASP.NET Core

Use the .NET 10 SDK to protect a minimal API or controller with Oath sessions.

## Try the example

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood. With the .NET 10 SDK, run the [example](../../examples/aspnet-api/Program.cs) in another terminal at the repository root.

```sh
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 \
  dotnet run --project examples/aspnet-api
```

The example listens on loopback port 8080. In a third terminal, check that an anonymous request returns `401`.

```sh
curl -i http://localhost:8080/me
```

Try the [protected endpoint](../../contracts/v1/README.md#try-a-protected-endpoint) or run the [.NET tests](../../CONTRIBUTING.md#aspnet-core).

## Register the scheme

Use a project reference to [BloodOath.csproj](BloodOath.csproj) with .NET 10. Register the authentication scheme before building the app.

```csharp
using BloodOath;
using System.Security.Claims;

builder.Services.AddAuthentication("BloodOath").AddBloodOath(options =>
{
    options.Origin = "https://app.example.org";
    options.Endpoint = "http://127.0.0.1:8787";
});
builder.Services.AddAuthorization();
```

## Protect a route

After building the app, use the native authorization middleware.

```csharp
app.UseAuthentication();
app.UseAuthorization();
app.MapGet("/me", (ClaimsPrincipal user) =>
    Results.Ok(user.FindFirstValue(ClaimTypes.NameIdentifier))).RequireAuthorization();
```

Use `[Authorize]` for controllers. The identity includes the stable user ID, name and email. The handler supplies no role or verification claims. Protected endpoints challenge anonymous requests with 401 and return 503 when validation fails. The default timeout is three seconds. Set `options.Timeout` to change it.

## Verify JWT access tokens offline

For a [JWT client](../../docs/issuer.md#choose-an-access-token-strategy), load the public JSON from the trusted issuer's `/oauth/jwks`. Keep the issuer, API audience and client ID in application configuration. Build one verifier at startup and replace it on [key rotation](../../docs/openid-provider.md#rotate-keys). The SDK makes no network requests during verification.

Pass the raw token from a single Bearer header. Reject missing or ambiguous credentials. This example checks the `profile` scope and returns a user ID for the configured issuer.

```csharp
using BloodOath;

var verifier = new AccessVerifier(jwksJson, new AccessRequirements(
    Issuer: "https://auth.example.org",
    Audience: "https://api.example.org",
    ClientId: "notes"));

string? Subject(string token)
{
    var claims = verifier.Verify(token);
    return claims is not null && claims.Scope.Split(' ').Contains("profile")
        ? claims.Subject : null;
}
```

Reject failed verification. Enforce business permissions separately. These helpers accept Blood Oath RS256 access tokens only. Existing session middleware continues to check cookies online. For immediate revocation or current custom attributes, use a [live lookup](../../docs/issuer.md#read-the-profile). Offline tokens can remain valid for up to five minutes after sign-out.

Run `mise run verify-access` from the repository root for the shared issuer and offline SDK checks.

## OAuth client

Reuse an [OAuth client](../../docs/issuer.md#oauth-client-sdks) for the lifetime of the application. Omit `Audience` for opaque tokens.

```csharp
using var client = new OAuthClient(new OAuthOptions(
    Issuer: "https://auth.example.org", ClientId: "notes",
    RedirectUri: "https://notes.example.org/cb", Audience: "https://api.example.org"));

var pending = client.Authorize();
// Save pending in the initiating browser's server-side session and redirect to pending.Url.
// Retrieve and remove it in the callback handler.
var pair = await pending.ExchangeAsync(callbackUrl, ct);
var profile = await client.ProfileAsync(pair.AccessToken, ct);
var claims = await client.VerifyAsync(pair.AccessToken, ct); // JWT only
var next = await client.RefreshAsync(pair.RefreshToken, ct);
await client.RevokeAsync(next.RefreshToken, ct);
```

Use `profile.Sub` with the issuer for identity. Reject null verification results and failed requests. Serialize refreshes and save both new tokens together.

## Protect a bearer route

Register the offline verifier with a dedicated authentication scheme. The handler supplies a name identifier, issuer, audience, client ID and scope. Access the full record with `HttpContext.Features.Get<AccessClaims>()`. Custom fields never become roles automatically.

```csharp
builder.Services.AddAuthentication("BloodOathBearer").AddBloodOathBearer(verifier);
builder.Services.AddAuthorization();
var app = builder.Build();
app.UseAuthentication();
app.UseAuthorization();
app.MapGet("/me", (HttpContext context) => {
    var claims = context.Features.Get<AccessClaims>()!;
    return Results.Ok(new { id = claims.Subject });
}).RequireAuthorization(policy => policy
    .AddAuthenticationSchemes("BloodOathBearer")
    .RequireAuthenticatedUser()
    .RequireAssertion(ctx => ctx.User.FindFirst("scope")?.Value.Split(' ').Contains("profile") == true));
```
