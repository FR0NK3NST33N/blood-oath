using System.Text.Json;
using BloodOath;

static void Check(bool ok) { if (!ok) throw new Exception("OAuth contract failed"); }
static async Task Reject(Task task)
{
    try { await task; } catch (OAuthException) { return; }
    throw new Exception("Expected rejection");
}

var line = Console.ReadLine()!;
if (JsonDocument.Parse(line).RootElement.TryGetProperty("probe", out _))
{
    OAuthClient? instance = null;
    for (var i = 0; i < 7; i++)
    {
        if (i > 0) line = Console.ReadLine()!;
        var value = JsonDocument.Parse(line).RootElement;
        if (i < 4)
        {
            instance?.Dispose();
            instance = new OAuthClient(JsonSerializer.Deserialize<OAuthOptions>(line, JsonSerializerOptions.Web)!);
            value = value.GetProperty("probe");
        }
        try { Console.WriteLine(await instance!.VerifyAsync(value.GetString()!) == null ? "no" : "yes"); }
        catch (OAuthException) { Console.WriteLine("no"); }
    }
    instance?.Dispose();
    return;
}
var options = JsonSerializer.Deserialize<OAuthOptions>(line, JsonSerializerOptions.Web)!;
var subject = JsonDocument.Parse(line).RootElement.GetProperty("subject").GetString();
using var client = new OAuthClient(options);
var pending = client.Authorize();
Console.WriteLine(pending.Url);
var reply = JsonDocument.Parse(Console.ReadLine()!).RootElement;
foreach (var invalid in reply.GetProperty("invalid").EnumerateArray())
    await Reject(pending.ExchangeAsync(invalid.GetString()!));
var callback = reply.GetProperty("callback").GetString()!;
var pair = await pending.ExchangeAsync(callback);
await Reject(pending.ExchangeAsync(callback));
Check((await client.ProfileAsync(pair.AccessToken)).Sub == subject);
if (options.Audience != null)
{
    Check((await client.VerifyAsync(pair.AccessToken))?.Subject == subject);
    if (options.Attributes)
    {
        var signed = (await client.VerifyAsync(pair.AccessToken))!.Attributes!;
        var live = (await client.ProfileAsync(pair.AccessToken)).OathAttributes!;
        foreach (var fields in new[] { signed, live })
            Check(fields.Count == 3 && fields["employee.team"].GetString() == "A"
                && fields["employee.level"].GetInt64() == 3 && fields["employee.active"].GetBoolean());
    }
    Check(await client.VerifyAsync(pair.AccessToken + "x") == null);
}
var next = await client.RefreshAsync(pair.RefreshToken);
Check(next.RefreshToken != pair.RefreshToken);
await Reject(client.ProfileAsync(pair.AccessToken));
Check((await client.ProfileAsync(next.AccessToken)).Sub == subject);
await client.RevokeAsync(next.RefreshToken);
await Reject(client.ProfileAsync(next.AccessToken));
await Reject(client.RefreshAsync(next.RefreshToken));
if (options.Audience != null) Check((await client.VerifyAsync(next.AccessToken))?.Subject == subject);
