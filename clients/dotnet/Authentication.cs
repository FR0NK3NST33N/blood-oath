using System.Security.Claims;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace BloodOath;

public sealed class OathOptions : AuthenticationSchemeOptions
{
    public string Origin { get; set; } = "";
    public string? Endpoint { get; set; }
    public TimeSpan Timeout { get; set; } = TimeSpan.FromSeconds(3);

    internal static bool ValidOrigin(string value, bool direct) =>
        Uri.TryCreate(value, UriKind.Absolute, out var uri) &&
        uri.UserInfo.Length == 0 && value == uri.GetLeftPart(UriPartial.Authority) &&
        (uri.Scheme == "https" || (uri.Scheme == "http" &&
         (uri.Host == "localhost" || (direct && uri.Host is "127.0.0.1" or "[::1]"))));
}

public static class AuthenticationExtensions
{
    public static AuthenticationBuilder AddBloodOath(this AuthenticationBuilder builder,
        Action<OathOptions> configure)
    {
        builder.Services.AddOptions<OathOptions>("BloodOath")
            .Validate(o => OathOptions.ValidOrigin(o.Origin, false) &&
                (o.Endpoint is null || OathOptions.ValidOrigin(o.Endpoint, true)) &&
                o.Timeout > TimeSpan.Zero && o.Timeout.TotalMilliseconds <= int.MaxValue,
                "Invalid Blood Oath origin, endpoint or timeout").ValidateOnStart();
        builder.Services.AddHttpClient("BloodOath", c => c.Timeout = Timeout.InfiniteTimeSpan)
            .RemoveAllLoggers()
            .ConfigurePrimaryHttpMessageHandler(() => new SocketsHttpHandler
            {
                AllowAutoRedirect = false, UseCookies = false, UseProxy = false
            });
        return builder.AddScheme<OathOptions, OathHandler>("BloodOath", configure);
    }
}

internal sealed class OathHandler(IOptionsMonitor<OathOptions> options, ILoggerFactory logger,
    UrlEncoder encoder, IHttpClientFactory clients)
    : AuthenticationHandler<OathOptions>(options, logger, encoder)
{
    private bool unavailable;

    private static string? SessionCookie(IEnumerable<string?> headers)
    {
        string? cookie = null;
        foreach (var header in headers)
        foreach (var field in (header ?? "").Split(';', StringSplitOptions.TrimEntries))
        {
            if (field.Split('=', 2)[0].Trim() != "__Host-oath") continue;
            if (cookie is not null || !Regex.IsMatch(field, @"\A__Host-oath=[a-f0-9]{64}\z")) return null;
            cookie = field;
        }
        return cookie;
    }

    protected override async Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        Response.Headers.CacheControl = "no-store";
        var cookie = SessionCookie(Request.Headers.Cookie);
        if (cookie is null) return AuthenticateResult.NoResult();
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(Context.RequestAborted);
        deadline.CancelAfter(Options.Timeout);
        using var client = clients.CreateClient("BloodOath");
        using var request = new HttpRequestMessage(HttpMethod.Get,
            (Options.Endpoint ?? Options.Origin) + "/api/auth/get-session");
        request.Headers.Host = new Uri(Options.Origin).Authority;
        request.Headers.Add("Cookie", cookie);
        request.Headers.Add("Cache-Control", "no-store");
        request.Headers.Add("Accept", "application/json");
        try
        {
            using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, deadline.Token);
            if ((int)response.StatusCode != 200 ||
                !string.Equals(response.Content.Headers.ContentType?.MediaType, "application/json",
                    StringComparison.OrdinalIgnoreCase)) return Unavailable();
            await response.Content.LoadIntoBufferAsync(16384, deadline.Token);
            var body = await response.Content.ReadAsByteArrayAsync(deadline.Token);
            if (!System.Text.Unicode.Utf8.IsValid(body)) return Unavailable();
            using var json = JsonDocument.Parse(body);
            return Decode(json.RootElement);
        }
        catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException
            or JsonException or InvalidOperationException or KeyNotFoundException or FormatException)
        {
            return Unavailable();
        }
    }

    private AuthenticateResult Decode(JsonElement root)
    {
        if (root.ValueKind == JsonValueKind.Null) return AuthenticateResult.NoResult();
        var user = root.GetProperty("user");
        var id = user.GetProperty("id").GetString();
        var name = user.GetProperty("name").GetString();
        var email = user.GetProperty("email").GetString();
        long expires = root.GetProperty("expires_at").GetInt64();
        if (id is null || !Regex.IsMatch(id, @"\A[a-f0-9]{32}\z") ||
            string.IsNullOrWhiteSpace(name) || name.EnumerateRunes().Count() > 128 ||
            email is null || email.EnumerateRunes().Count() > 254 ||
            !Regex.IsMatch(email, @"\A[^@\s]+@[^@\s]+\z") ||
            expires is <= 0 or > 9007199254740991) return Unavailable();
        if (expires <= DateTimeOffset.UtcNow.ToUnixTimeSeconds()) return AuthenticateResult.NoResult();
        var identity = new ClaimsIdentity([
            new Claim(ClaimTypes.NameIdentifier, id),
            new Claim(ClaimTypes.Name, name),
            new Claim(ClaimTypes.Email, email)
        ], Scheme.Name);
        return AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), Scheme.Name));
    }

    private AuthenticateResult Unavailable()
    {
        unavailable = true;
        return AuthenticateResult.Fail("Session validation unavailable");
    }

    protected override Task HandleChallengeAsync(AuthenticationProperties properties)
    {
        Response.StatusCode = unavailable ? 503 : 401;
        return Task.CompletedTask;
    }
}
