using NUnit.Framework;
using duHastNet.DocManager.Core.Services;

namespace duHastNet.DocManager.Core.Tests.Services;

[TestFixture]
public class SettingsServiceTests_Types
{
    private sealed class Holder
    {
        public object? Value { get; set; }
    }

    [Test]
    public async Task LoadAsync_DoesNotCreateForeignTypes()
    {
        var folder = Path.Combine(Path.GetTempPath(), "settings-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try
        {
            File.WriteAllText(
                Path.Combine(folder, "holder.json"),
                "{ \"Value\": { \"$type\": \"System.Diagnostics.ProcessStartInfo, System.Diagnostics.Process\" } }");
            var service = new SettingsService(folder);

            var result = await service.LoadAsync<Holder>("holder.json");

            Assert.That(result?.Value, Is.Null);
        }
        finally
        {
            Directory.Delete(folder, true);
        }
    }
}
