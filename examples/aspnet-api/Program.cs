using BloodOath;
using System.Security.Claims;

var builder = WebApplication.CreateBuilder(args);
builder.WebHost.UseUrls("http://127.0.0.1:" + (Environment.GetEnvironmentVariable("PORT") ?? "8080"));
builder.Services.AddAuthentication("BloodOath").AddBloodOath(options =>
{
    options.Origin = builder.Configuration["OATH_ORIGIN"] ?? "";
    options.Endpoint = builder.Configuration["OATH_ENDPOINT"];
});
builder.Services.AddAuthorization();

var app = builder.Build();
app.UseAuthentication();
app.UseAuthorization();
app.MapGet("/me", (ClaimsPrincipal user) => new
{
    id = user.FindFirstValue(ClaimTypes.NameIdentifier),
    email = user.FindFirstValue(ClaimTypes.Email),
    name = user.Identity!.Name
}).RequireAuthorization();
app.Run();
