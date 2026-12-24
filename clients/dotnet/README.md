# Blood Oath for ASP.NET Core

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

After building the app, use the native authorization middleware.

```csharp
app.UseAuthentication();
app.UseAuthorization();
app.MapGet("/me", (ClaimsPrincipal user) =>
    Results.Ok(user.FindFirstValue(ClaimTypes.NameIdentifier))).RequireAuthorization();
```

Use `[Authorize]` for controllers. The identity includes the stable user ID, name and email. The handler supplies no role or verification claims. Protected endpoints challenge anonymous requests with 401 and return 503 when validation fails. The default timeout is three seconds. Set `options.Timeout` to change it.

Run `mise run verify-dotnet` to build and test the [example](../../examples/aspnet-api/Program.cs). To run manually, start `mise run serve` and use another terminal at the repository root.

```sh
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 \
  mise exec dotnet@10.0.405 -- dotnet run --project examples/aspnet-api
```

The example listens on loopback port 8080. See the [session contract](../../contracts/v1/README.md) for deployment assumptions.
