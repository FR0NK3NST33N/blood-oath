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
