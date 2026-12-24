using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.WebUtilities;

namespace BloodOath;

public sealed record OAuthOptions(string Issuer, string ClientId, string RedirectUri, string? Audience = null, bool Attributes = false);
public sealed record Tokens(string AccessToken, string RefreshToken, string TokenType, int ExpiresIn, string Scope);
public sealed record Profile(string Iss, string ClientId, string Sub, string Name, Dictionary<string, JsonElement>? OathAttributes = null);
public sealed class OAuthException() : Exception("Blood Oath OAuth request failed");

/// <summary>Reuse a client across requests to share connections and the public key cache.</summary>
public sealed class OAuthClient : IDisposable
{
    private readonly OAuthOptions options;
    private string Scope => options.Attributes ? "profile oath:attributes" : "profile";
    private readonly HttpClient http = new(new SocketsHttpHandler
    {
        AllowAutoRedirect = false, UseCookies = false, UseProxy = false, ActivityHeadersPropagator = null
    }) { Timeout = TimeSpan.FromSeconds(3), MaxResponseContentBufferSize = 65536 };
    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower, AllowDuplicateProperties = false
    };
    private readonly SemaphoreSlim loading = new(1);
    private sealed record Snapshot(AccessVerifier Verifier, long Expires);
    private volatile Snapshot? keys;
    private long retry;

    public OAuthClient(OAuthOptions options)
    {
        if (!OathOptions.ValidOrigin(options.Issuer, false) ||
            (options.Audience != null && !OathOptions.ValidOrigin(options.Audience, false)) ||
            !Regex.IsMatch(options.ClientId, @"\A[A-Za-z0-9._~-]{1,128}\z") ||
            !Uri.TryCreate(options.RedirectUri, UriKind.Absolute, out var uri) ||
            !OathOptions.ValidOrigin(uri.GetLeftPart(UriPartial.Authority), false) ||
            uri.UserInfo != "" || uri.AbsoluteUri != options.RedirectUri ||
            uri.Query != "" || uri.Fragment != "") throw new ArgumentException("Invalid OAuth options");
        this.options = options;
    }

    public void Dispose() { http.Dispose(); loading.Dispose(); }

    public Authorization Authorize() => new(this);

    public sealed class Authorization
    {
        public string Url { get; }
        private readonly OAuthClient client;
        private readonly string verifier = Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(32));
        private readonly string state = Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(32));
        private readonly long until = Environment.TickCount64 + 600000;
        private int used;

        internal Authorization(OAuthClient client)
        {
            this.client = client;
            var o = client.options;
            Url = QueryHelpers.AddQueryString(o.Issuer + "/oauth/authorize", new Dictionary<string, string?>
            {
                ["client_id"] = o.ClientId, ["redirect_uri"] = o.RedirectUri, ["state"] = state,
                ["response_type"] = "code", ["scope"] = client.Scope, ["code_challenge_method"] = "S256",
                ["code_challenge"] = WebEncoders.Base64UrlEncode(SHA256.HashData(Encoding.ASCII.GetBytes(verifier)))
            });
        }

        public async Task<Tokens> ExchangeAsync(string callback, CancellationToken ct = default)
        {
            var o = client.options;
            if (Environment.TickCount64 >= until || !callback.StartsWith(o.RedirectUri + "?", StringComparison.Ordinal)
                || callback.Contains('#')) throw new OAuthException();
            var query = QueryHelpers.ParseQuery(callback[o.RedirectUri.Length..]);
            if (query.Count != 3 || query.Values.Any(v => v.Count != 1) ||
                !query.TryGetValue("state", out var s) || s != state ||
                !query.TryGetValue("iss", out var iss) || iss != o.Issuer ||
                !query.TryGetValue("code", out var code) || !Regex.IsMatch(code.ToString(), @"\A[a-f0-9]{64}\z")
                || Interlocked.Exchange(ref used, 1) != 0) throw new OAuthException();
            return await client.GetTokens(new() {
                ["grant_type"] = "authorization_code", ["code"] = code.ToString(),
                ["code_verifier"] = verifier, ["redirect_uri"] = o.RedirectUri
            }, ct);
        }
    }

    private async Task<T> Request<T>(string path, CancellationToken ct,
        Dictionary<string, string>? form = null, string? token = null)
    {
        using var req = new HttpRequestMessage(form == null ? HttpMethod.Get : HttpMethod.Post, options.Issuer + path);
        req.Headers.CacheControl = new CacheControlHeaderValue { NoStore = true };
        if (token != null) req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        if (form != null)
        {
            form["client_id"] = options.ClientId;
            req.Content = new FormUrlEncodedContent(form);
        }
        try
        {
            using var response = await http.SendAsync(req, ct);
            if ((int)response.StatusCode != 200) throw new OAuthException();
            if (path == "/oauth/revoke") return default!;
            if (response.Content.Headers.ContentType?.MediaType != "application/json") throw new OAuthException();
            var data = await response.Content.ReadAsByteArrayAsync(ct);
            return JsonSerializer.Deserialize<T>(data, Json) ?? throw new OAuthException();
        }
        catch (Exception e) when (e is HttpRequestException or JsonException or TaskCanceledException)
        { throw new OAuthException(); }
    }

    private bool Access(string? token) => token is { Length: <= 3500 } && Regex.IsMatch(token,
        options.Audience == null ? @"\Aoath_at_[a-f0-9]{64}\z" : @"\A[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\z");
    private static bool RefreshToken(string? token) => token != null && Regex.IsMatch(token, @"\Aoath_rt_[a-f0-9]{64}\z");

    private async Task<Tokens> GetTokens(Dictionary<string, string> form, CancellationToken ct)
    {
        var t = await Request<Tokens>("/oauth/token", ct, form);
        if (!Access(t.AccessToken) || !RefreshToken(t.RefreshToken) || t.TokenType != "Bearer"
            || t.Scope != Scope || t.ExpiresIn is < 1 or > 300) throw new OAuthException();
        return t;
    }

    public async Task<Tokens> RefreshAsync(string token, CancellationToken ct = default)
    {
        if (!RefreshToken(token)) throw new OAuthException();
        return await GetTokens(new() { ["grant_type"] = "refresh_token", ["refresh_token"] = token }, ct);
    }

    public async Task RevokeAsync(string token, CancellationToken ct = default)
    {
        if (!RefreshToken(token) && !Access(token)) throw new OAuthException();
        await Request<object>("/oauth/revoke", ct, new() { ["token"] = token });
    }

    public async Task<Profile> ProfileAsync(string token, CancellationToken ct = default)
    {
        if (!Access(token)) throw new OAuthException();
        var p = await Request<Profile>("/oauth/profile", ct, token: token);
        if (p.Iss != options.Issuer || p.ClientId != options.ClientId || string.IsNullOrEmpty(p.Sub)
            || (options.Attributes && (p.OathAttributes == null || !AccessVerifier.ValidFields(p.OathAttributes)))
            || string.IsNullOrEmpty(p.Name)) throw new OAuthException();
        return p;
    }

    private sealed record Discovery(string Issuer, string JwksUri);

    public async Task<AccessClaims?> VerifyAsync(string token, CancellationToken ct = default)
    {
        if (options.Audience == null || !Access(token)) return null;
        var snapshot = keys;
        if (snapshot != null && snapshot.Expires > Environment.TickCount64 &&
            snapshot.Verifier.Verify(token) is { } verified) return verified;
        await loading.WaitAsync(ct);
        try
        {
            if (snapshot == keys)
            {
                if (Environment.TickCount64 < retry) return null;
                retry = Environment.TickCount64 + 5000;
                var doc = await Request<Discovery>("/.well-known/openid-configuration", ct);
                if (doc.Issuer != options.Issuer || doc.JwksUri != options.Issuer + "/oauth/jwks") throw new OAuthException();
                var jwks = await Request<JsonElement>("/oauth/jwks", ct);
                var verifier = new AccessVerifier(jwks.GetRawText(), new(options.Issuer, options.Audience, options.ClientId));
                keys = new(verifier, Environment.TickCount64 + 60000);
            }
            return keys?.Verifier.Verify(token);
        }
        finally { loading.Release(); }
    }
}
