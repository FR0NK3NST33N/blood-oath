using System.Security.Claims;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace BloodOath;

public static class BearerExtensions
{
    public const string Scheme = "BloodOathBearer";

    public static AuthenticationBuilder AddBloodOathBearer(this AuthenticationBuilder builder,
        AccessVerifier verifier) =>
        builder.AddScheme<BearerOptions, BearerHandler>(Scheme, options => options.Verifier = verifier);
}

internal sealed class BearerOptions : AuthenticationSchemeOptions
{
    public AccessVerifier Verifier { get; set; } = null!;
}

internal sealed class BearerHandler(IOptionsMonitor<BearerOptions> options, ILoggerFactory logger, UrlEncoder encoder)
    : AuthenticationHandler<BearerOptions>(options, logger, encoder)
{
    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        Response.Headers.CacheControl = "no-store";
        var headers = Request.Headers.Authorization;
        if (headers.Count != 1 || headers[0] is not string value ||
            !value.StartsWith("Bearer ", StringComparison.OrdinalIgnoreCase) ||
            Options.Verifier.Verify(value[7..]) is not { } access)
            return Task.FromResult(AuthenticateResult.Fail("Expected a valid access token"));

        var identity = new ClaimsIdentity([
            new Claim(ClaimTypes.NameIdentifier, access.Subject),
            new Claim("iss", access.Issuer), new Claim("aud", access.Audience),
            new Claim("client_id", access.ClientId), new Claim("scope", access.Scope)
        ], Scheme.Name);
        Context.Features.Set(access);
        return Task.FromResult(AuthenticateResult.Success(
            new AuthenticationTicket(new ClaimsPrincipal(identity), Scheme.Name)));
    }

    protected override Task HandleChallengeAsync(AuthenticationProperties properties)
    {
        Response.Headers.WWWAuthenticate = "Bearer";
        Response.StatusCode = 401;
        return Task.CompletedTask;
    }
}
