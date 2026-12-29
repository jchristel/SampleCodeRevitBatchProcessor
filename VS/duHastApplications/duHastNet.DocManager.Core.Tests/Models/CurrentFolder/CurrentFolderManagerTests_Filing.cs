using NUnit.Framework;
using duHastNet.DocManager.Core.Models;
using duHastNet.DocManager.Core.Models.CurrentFolder;

namespace duHastNet.DocManager.Core.Tests.Models.CurrentFolder;

/// <summary>
/// Tests for moving files: superseding old revisions and filing incoming ones.
/// </summary>
[TestFixture]
public class CurrentFolderManagerTests_Filing
{
    private string _root = string.Empty;
    private string _incoming = string.Empty;
    private string _current = string.Empty;
    private string _superseded = string.Empty;

    [SetUp]
    public void SetUp()
    {
        _root = Path.Combine(Path.GetTempPath(), "filing-" + Guid.NewGuid().ToString("N"));
        _incoming = Directory.CreateDirectory(Path.Combine(_root, "incoming")).FullName;
        _current = Directory.CreateDirectory(Path.Combine(_root, "current")).FullName;
        _superseded = Directory.CreateDirectory(Path.Combine(_root, "superseded")).FullName;
    }

    [TearDown]
    public void TearDown() => Directory.Delete(_root, true);

    private CurrentFolderManager Manager(string? superseded)
    {
        var settings = new CurrentFolderManagerSettings
        {
            IncomingFolderPath = _incoming,
            CurrentFolderPath = _current,
            SupersededFolderPath = superseded,
            RevisionPrefix = "[",
            RevisionSuffix = "]",
        };
        settings.AddSupportedFileType(new SupportedFileType(".pdf", "pdf", null));
        return new CurrentFolderManager(settings);
    }

    private static List<Document> Documents(params string[] numbers) =>
        numbers.Select((number, i) => new Document(number, number) { Id = i + 1 }).ToList();

    private static void Touch(string folder, string name) => File.WriteAllText(Path.Combine(folder, name), name);

    private static bool Exists(string folder, string name) => File.Exists(Path.Combine(folder, name));

    private static bool Run(CurrentFolderManager manager, List<Document> documents)
    {
        manager.GetIncomingFilesMetadata(documents);
        return manager.SupersedeDocuments(documents);
    }

    private static string Log(CurrentFolderManager manager) =>
        string.Join("\n", manager.MatchedDocuments.SelectMany(d => d.ProcessMessages).Select(m => m.message));

    [Test]
    public void NewRevision_SupersedesTheOldOne()
    {
        Touch(_current, "DOC-1[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");

        var result = Run(Manager(_superseded), Documents("DOC-1"));

        Assert.That(result, Is.True);
        Assert.That(Exists(_current, "DOC-1[B].pdf"));
        Assert.That(Exists(_superseded, "DOC-1[A].pdf"));
    }

    [TestCase(true)]
    [TestCase(false)]
    public void AnotherDocumentWithALongerNumber_IsNotSuperseded(bool otherDocumentKnown)
    {
        Touch(_current, "DOC-10[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");

        Run(Manager(_superseded), otherDocumentKnown ? Documents("DOC-1", "DOC-10") : Documents("DOC-1"));

        Assert.That(Exists(_current, "DOC-10[A].pdf"));
        Assert.That(Exists(_current, "DOC-1[B].pdf"));
    }

    [Test]
    public void MissingSupersededFolder_MovesNothingAndFails()
    {
        Touch(_current, "DOC-1[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");

        var result = Run(Manager(null), Documents("DOC-1"));

        Assert.That(result, Is.False);
        Assert.That(Exists(_current, "DOC-1[A].pdf"));
        Assert.That(Exists(_incoming, "DOC-1[B].pdf"));
    }

    [TestCase("DOC-1 B].pdf")]
    [TestCase("DOC-1[B.pdf")]
    [TestCase("DOC-1[].pdf")]
    public void MalformedRevision_IsNotFiled(string fileName)
    {
        Touch(_current, "DOC-1[A].pdf");
        Touch(_incoming, fileName);

        Run(Manager(_superseded), Documents("DOC-1"));

        Assert.That(Exists(_incoming, fileName));
        Assert.That(Exists(_current, "DOC-1[A].pdf"));
    }

    [Test]
    public void FailedMove_IsNotLoggedAsSuccess_AndThePreviousVersionStays()
    {
        Touch(_current, "DOC-1[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");
        // a folder with the name of the file makes the move fail
        Directory.CreateDirectory(Path.Combine(_current, "DOC-1[B].pdf"));
        var manager = Manager(_superseded);

        var result = Run(manager, Documents("DOC-1"));

        Assert.That(result, Is.False);
        Assert.That(Log(manager), Does.Not.Contain("moved to current folder successfully"));
        Assert.That(Exists(_incoming, "DOC-1[B].pdf"));
        Assert.That(Exists(_current, "DOC-1[A].pdf"));
    }

    [Test]
    public void LockedOldVersion_KeepsTheNewOneInIncoming()
    {
        Assume.That(OperatingSystem.IsWindows(), "file locks are only enforced on Windows");
        Touch(_current, "DOC-1[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");
        using var held = File.Open(Path.Combine(_current, "DOC-1[A].pdf"), FileMode.Open, FileAccess.Read, FileShare.Read);

        var result = Run(Manager(_superseded), Documents("DOC-1"));

        Assert.That(result, Is.False);
        Assert.That(Exists(_incoming, "DOC-1[B].pdf"));
        Assert.That(Exists(_current, "DOC-1[B].pdf"), Is.False);
    }

    [Test]
    public void SupersededFolderInsideCurrentFolder_IsNotSearched()
    {
        var nested = Directory.CreateDirectory(Path.Combine(_current, "superseded")).FullName;
        Touch(nested, "DOC-1[A].pdf");
        Touch(_incoming, "DOC-1[B].pdf");

        var result = Run(Manager(nested), Documents("DOC-1"));

        Assert.That(result, Is.True);
        Assert.That(Directory.GetFiles(nested).Select(Path.GetFileName), Is.EqualTo(new[] { "DOC-1[A].pdf" }));
    }
}
