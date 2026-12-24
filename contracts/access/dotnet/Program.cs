using BloodOath;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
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

var first = suite.Cases[0];
var services = new ServiceCollection();
services.AddLogging();
services.AddAuthentication(BearerExtensions.Scheme).AddBloodOathBearer(new AccessVerifier(first.Keys, expected));
using var provider = services.BuildServiceProvider();
var bearer = "Bearer " + first.Token;
foreach (string[] values in new string[][] { [bearer], [], [bearer, bearer], ["Basic " + first.Token], [bearer + "x"] })
{
    using var scope = provider.CreateScope();
    var ctx = new DefaultHttpContext { RequestServices = scope.ServiceProvider };
    ctx.Request.Headers.Authorization = values;
    var result = await ctx.AuthenticateAsync();
    var ok = values.Length == 1 && values[0] == bearer;
    if (result.Succeeded != ok || ctx.Response.Headers.CacheControl != "no-store") throw new Exception("bearer authentication");
    if (ok && ctx.Features.Get<AccessClaims>()?.Subject != first.Subject) throw new Exception("missing identity");
    if (!ok)
    {
        await ctx.ChallengeAsync();
        if (ctx.Response.StatusCode != 401 || ctx.Response.Headers.WWWAuthenticate != "Bearer") throw new Exception("bearer challenge");
    }
}

record Suite(string Issuer, string Audience, string Client, string[] InvalidKeys, Case[] Cases);
record Case(string Name, string Keys, string Token, string Subject);
