using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.WebUtilities;

namespace BloodOath;

public sealed record AccessRequirements(string Issuer, string Audience, string ClientId);
public sealed record AccessClaims(string Issuer, string Audience, string ClientId, string Subject,
    string Scope, string Id, long IssuedAt, long ExpiresAt, IReadOnlyDictionary<string, JsonElement>? Attributes = null);

/// <summary>Offline access-token verification. Replace on key rotation. Cannot detect revocation.</summary>
public sealed class AccessVerifier
{
    private readonly AccessRequirements expected;
    private readonly Dictionary<string, RSAParameters> keys = new();
    private static readonly JsonDocumentOptions Strict = new() { AllowDuplicateProperties = false, MaxDepth = 4 };

    private static bool Identifier(string value) => Regex.IsMatch(value, @"\A[A-Za-z0-9._~-]{1,128}\z");

    private static byte[] Decode(string value)
    {
        var bytes = WebEncoders.Base64UrlDecode(value);
        if (bytes.Length == 0 || WebEncoders.Base64UrlEncode(bytes) != value) throw new FormatException();
        return bytes;
    }

    private static string Field(JsonElement obj, string name) =>
        obj.GetProperty(name).GetString() is { Length: > 0 } text ? text : throw new FormatException();

    public AccessVerifier(string jwks, AccessRequirements expected)
    {
        if (!OathOptions.ValidOrigin(expected.Issuer, false) || !OathOptions.ValidOrigin(expected.Audience, false)
            || !Identifier(expected.ClientId)) throw new ArgumentException("Invalid access requirements");
        this.expected = expected;
        using var doc = JsonDocument.Parse(jwks, Strict);
        var set = doc.RootElement.GetProperty("keys");
        if (set.GetArrayLength() is < 1 or > 8) throw new FormatException("Invalid JWKS");
        var seen = new HashSet<string>();
        foreach (var key in set.EnumerateArray())
        {
            var kid = Field(key, "kid");
            var n = Field(key, "n");
            var modulus = Decode(n);
            if (key.EnumerateObject().Count() != 6 || !Identifier(kid) || !seen.Add(n)
                || Field(key, "kty") != "RSA" || Field(key, "alg") != "RS256" || Field(key, "use") != "sig"
                || Field(key, "e") != "AQAB" || modulus.Length is < 256 or > 512 || modulus[0] < 128
                || (modulus[^1] & 1) == 0 || !keys.TryAdd(kid, new RSAParameters { Modulus = modulus, Exponent = [1, 0, 1] }))
                throw new FormatException("Invalid JWK");
        }
    }

    internal static bool ValidFields(IReadOnlyDictionary<string, JsonElement> fields) =>
        fields.Count <= 32 && fields.All(f => Regex.IsMatch(f.Key, @"\A[A-Za-z][A-Za-z0-9_]{0,63}\.[A-Za-z][A-Za-z0-9_]{0,63}\z") &&
            (f.Value.ValueKind switch {
                JsonValueKind.True or JsonValueKind.False => true,
                JsonValueKind.String => Encoding.UTF8.GetByteCount(f.Value.GetString()!) <= 512,
                JsonValueKind.Number => f.Value.TryGetInt64(out var n) && n is >= -9007199254740991 and <= 9007199254740991,
                _ => false
            }));

    public AccessClaims? Verify(string token)
    {
        if (string.IsNullOrEmpty(token) || token.Length > 3500) return null;
        try
        {
            var parts = token.Split('.');
            if (parts.Length != 3) return null;
            using var header = JsonDocument.Parse(Decode(parts[0]), Strict);
            var h = header.RootElement;
            if (h.EnumerateObject().Count() != 3 || Field(h, "typ") != "at+jwt" || Field(h, "alg") != "RS256"
                || !keys.TryGetValue(Field(h, "kid"), out var key)) return null;
            using var rsa = RSA.Create(key);
            if (!rsa.VerifyData(Encoding.ASCII.GetBytes(parts[0] + "." + parts[1]), Decode(parts[2]),
                HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1)) return null;
            using var payload = JsonDocument.Parse(Decode(parts[1]), Strict);
            var c = payload.RootElement;
            var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            var iat = c.GetProperty("iat").GetInt64();
            var exp = c.GetProperty("exp").GetInt64();
            Dictionary<string, JsonElement>? fields = null;
            if (c.TryGetProperty("oath_attributes", out var attributes))
            {
                fields = attributes.Deserialize<Dictionary<string, JsonElement>>();
                if (fields == null || !ValidFields(fields) || !Field(c, "scope").EndsWith(" oath:attributes", StringComparison.Ordinal)) return null;
            }
            if (c.EnumerateObject().Count() != (fields == null ? 8 : 9) || Field(c, "iss") != expected.Issuer
                || Field(c, "aud") != expected.Audience || Field(c, "client_id") != expected.ClientId
                || iat < 0 || iat > now || exp <= now || exp - iat > 300) return null;
            return new(expected.Issuer, expected.Audience, expected.ClientId, Field(c, "sub"),
                Field(c, "scope"), Field(c, "jti"), iat, exp, fields);
        }
        catch (Exception e) when (e is JsonException or FormatException or InvalidOperationException
            or KeyNotFoundException or CryptographicException or ArgumentException)
        {
            return null;
        }
    }
}
