using BloodOath;
using System.Text.Json;

var suite = JsonSerializer.Deserialize<Suite>(Console.In.ReadToEnd(), JsonSerializerOptions.Web)!;
var expected = new AccessRequirements(suite.Issuer, suite.Audience, suite.Client);
foreach (var keys in suite.InvalidKeys)
{
    try { _ = new AccessVerifier(keys, expected); }
    catch (FormatException) { continue; }
    throw new Exception("Invalid JWKS accepted");
}
foreach (var test in suite.Cases)
{
    var claims = new AccessVerifier(test.Keys, expected).Verify(test.Token);
    if ((claims?.Subject ?? "") != test.Subject || claims is { Scope: not "openid profile" })
        throw new Exception(test.Name);
}

record Suite(string Issuer, string Audience, string Client, string[] InvalidKeys, Case[] Cases);
record Case(string Name, string Keys, string Token, string Subject);
