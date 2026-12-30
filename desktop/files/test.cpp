#include "FilePortal.h"
#include "FolderModel.h"

#include <QDBusArgument>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusServer>
#include <QDBusObjectPath>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>

namespace {
void make(const QString &path, const QDateTime &when = {}) {
    QFile file(path);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write("x");
    file.flush();
    if (when.isValid()) QVERIFY(file.setFileTime(when, QFileDevice::FileModificationTime));
}
QStringList names(const QList<Entry> &entries) {
    QStringList found;
    for (const Entry &entry : entries) found += entry.name;
    return found;
}
}

class FilesTest : public QObject {
    Q_OBJECT
    QTemporaryDir m_home;

private slots:
    void initTestCase() {
        qputenv("HOME", m_home.path().toUtf8());
        qputenv("XDG_DATA_HOME", (m_home.path() + "/.local/share").toUtf8());
        qputenv("XDG_CONFIG_HOME", (m_home.path() + "/.config").toUtf8());
        for (const char *name : {"Downloads", "Pictures/Screenshots", "Documents", ".local/share", "Saves"})
            QVERIFY(QDir(m_home.path()).mkpath(QLatin1String(name)));
    }

    void folders() {
        QTemporaryDir folder;
        const QDir dir(folder.path());
        const QDateTime now = QDateTime::currentDateTime();
        make(dir.filePath("old.txt"), now.addDays(-3));
        make(dir.filePath("New.PNG"), now.addDays(-1));
        make(dir.filePath("Clip.mp4"), now.addDays(-2));
        make(dir.filePath(".secret"));
        QVERIFY(dir.mkdir("Part 10") && dir.mkdir("Part 9") && dir.mkdir("a"));
        QCOMPARE(names(FolderModel::read({folder.path(), {}, {}, false, false})), QStringList({"a", "Part 9", "Part 10", "New.PNG", "Clip.mp4", "old.txt"}));
        QCOMPARE(names(FolderModel::read({folder.path(), {}, {}, true, false})), QStringList({"a", "Part 9", "Part 10"}));
        QCOMPARE(names(FolderModel::read({folder.path(), {"*.png"}, {}, false, false})), QStringList({"a", "Part 9", "Part 10", "New.PNG"}));
        QCOMPARE(names(FolderModel::read({folder.path(), {"*.tx?"}, {"video/*"}, false, false})), QStringList({"a", "Part 9", "Part 10", "Clip.mp4", "old.txt"}));
        QCOMPARE(names(FolderModel::read({folder.path(), {"*"}, {}, false, true})).size(), 7);
        const auto all = FolderModel::read({folder.path(), {}, {}, false, false});
        QCOMPARE(all[3].kind, "picture");
        QVERIFY(all[3].thumbnail.startsWith("file:///"));
        QCOMPARE(all[4].kind, "video");
        QCOMPARE(all[4].thumbnail, "");
    }

    void recentFiles() {
        const QDir home(m_home.path());
        const QDateTime now = QDateTime::currentDateTime();
        make(home.filePath("Downloads/new.zip"), now.addSecs(-60));
        make(home.filePath("Pictures/Screenshots/shot.png"), now.addDays(-1));
        make(home.filePath("Saves/game.sav"), now.addDays(-300));
        QFile list(home.filePath(".local/share/recently-used.xbel"));
        QVERIFY(list.open(QIODevice::WriteOnly));
        const QString line = "<bookmark href=\"file://%1\" added=\"2020-01-01T00:00:00Z\" modified=\"%2\" visited=\"2020-01-01T00:00:00Z\"/>";
        list.write(("<?xml version=\"1.0\"?><xbel>" + line.arg(home.filePath("Saves/game.sav"), now.addSecs(-3600).toUTC().toString(Qt::ISODate))
            + line.arg("/gone.txt", now.toUTC().toString(Qt::ISODate)) + "</xbel>").toUtf8());
        list.close();
        QCOMPARE(names(FolderModel::read({})), QStringList({"new.zip", "game.sav", "shot.png"}));
        QCOMPARE(names(FolderModel::read({{}, {}, {}, true, false})), QStringList({"Downloads", "Saves", "Screenshots"}));
        QCOMPARE(names(FolderModel::read({{}, {}, {"image/*"}, false, false})), QStringList({"shot.png"}));
    }

    void model() {
        QTemporaryDir folder;
        make(folder.filePath("One.txt"));
        FolderModel model;
        model.setFolder(folder.path());
        QTRY_VERIFY(model.ready() && model.count() == 1);
        QVERIFY(model.writable());
        QVERIFY(!model.pictures());
        // What arrives while it is open.
        make(folder.filePath("two.png"));
        make(folder.filePath("three.png"));
        QTRY_COMPARE(model.count(), 3);
        QVERIFY(model.pictures());
        model.setSearch("ON");
        QCOMPARE(model.count(), 1);
        QCOMPARE(model.at(0)["name"], "One.txt");
        QCOMPARE(model.indexOf(folder.filePath("two.png")), -1);
        model.setSearch("");
        QVERIFY(model.indexOf(folder.filePath("two.png")) >= 0);
        QCOMPARE(model.at(9), QVariantMap());
    }

    void days() {
        const QDateTime now(QDate(2026, 12, 30), QTime(1, 0));
        QCOMPARE(FolderModel::day(now.addSecs(-60), now), "Today");
        QCOMPARE(FolderModel::day(now.addSecs(-7200), now), "Yesterday");
        QCOMPARE(FolderModel::day(now.addDays(-4), now), "Dec 26");
        QCOMPARE(FolderModel::day(now.addYears(-1), now), "Dec 30, 2025");
    }

    void helpers() {
        QTemporaryDir folder;
        make(folder.filePath("a.txt"));
        QCOMPARE(FolderModel::freePaths(folder.path(), {"a.txt", "a.txt", "b", ".c"}),
            QStringList({folder.filePath("a 2.txt"), folder.filePath("a 3.txt"), folder.filePath("b"), folder.filePath(".c")}));
        QCOMPARE(FolderModel::makeFolder(folder.path(), "../x"), "");
        QCOMPARE(FolderModel::makeFolder(folder.path(), "x"), folder.filePath("x"));
        QCOMPARE(FolderModel::makeFolder(folder.path(), "x"), "");
        QCOMPARE(FolderModel::kindOf(folder.filePath("x")), "folder");
        QCOMPARE(FolderModel::kindOf(folder.filePath("a.txt")), "file");
        QCOMPARE(FolderModel::kindOf(folder.filePath("y")), "");
        QCOMPARE(FolderModel::subject({"*.png", "*.[jJ][pP][gG]"}, {}), "image");
        QCOMPARE(FolderModel::subject({}, {"video/*"}), "video");
        QCOMPARE(FolderModel::subject({"*.png", "*.pdf"}, {}), "");
        // Firefox's own.
        QCOMPARE(FolderModel::subject(QStringLiteral("*.jpe;*.jpg;*.jpeg;*.gif;*.png;*.bmp;*.ico;*.svg;*.svgz;*.tif;*.tiff;*.ai;*.drw;"
            "*.pct;*.psp;*.xcf;*.psd;*.raw;*.webp;*.heic").split(';'), {}), "image");
        QCOMPARE(FolderModel::subject({"*"}, {}), "");
        QCOMPARE(FolderModel::subject({}, {}), "");
        const auto places = FolderModel::places();
        QCOMPARE(places[0].toMap()["path"], m_home.path());
        QCOMPARE(places[1].toMap()["name"], "Downloads");
    }

    // The same messages as the portal's, but without a bus.
    void portal() {
        FilePortal portal;
        QDBusServer server;
        QObject::connect(&server, &QDBusServer::newConnection, &portal, [&](QDBusConnection connection) {
            static QList<QDBusConnection> kept;
            kept += connection;
            QVERIFY(connection.registerVirtualObject("/org/freedesktop/portal/desktop", &portal, QDBusConnection::SubPath));
        });
        auto client = QDBusConnection::connectToPeer(server.address(), "client");
        QTest::qWait(100);
        const auto call = [&](const QString &method, const QVariantMap &options, const QString &handle) {
            auto message = QDBusMessage::createMethodCall({}, "/org/freedesktop/portal/desktop", "org.freedesktop.impl.portal.FileChooser", method);
            message << QVariant::fromValue(QDBusObjectPath(handle)) << "an.app" << "" << "Title" << options;
            return client.asyncCall(message);
        };
        using Reply = QDBusPendingReply<uint, QVariantMap>;

        QDBusArgument filters;
        filters.beginArray(QMetaType::fromName("Filter"));
        for (const char *name : {"Pictures (*.png *.jpg)", "All"}) {
            filters.beginStructure();
            filters << QString(name);
            filters.beginArray(QMetaType::fromName("Rule"));
            filters.beginStructure();
            filters << 0u << QString("*.png");
            filters.endStructure();
            filters.endArray();
            filters.endStructure();
        }
        filters.endArray();
        Reply open = call("OpenFile", {{"multiple", true}, {"current_folder", QByteArray("/tmp/caf\xc3\xa9\0", 10)}, {"filters", QVariant::fromValue(filters)}}, "/org/freedesktop/portal/desktop/request/1");
        Reply save = call("SaveFile", {{"current_name", "../evil.txt"}, {"current_file", QByteArray("/tmp/old.txt")}, {"choices", 7}}, "/org/freedesktop/portal/desktop/request/2");
        QTRY_COMPARE(portal.request()["kind"], "open");
        QCOMPARE(portal.request()["several"], true);
        QCOMPARE(portal.request()["app"], "an.app");
        QCOMPARE(portal.request()["folder"], QString::fromUtf8("/tmp/caf\xc3\xa9"));
        const auto shown = portal.request()["filters"].toList();
        QCOMPARE(shown.size(), 2);
        QCOMPARE(shown[0].toMap()["name"], "Pictures");
        QCOMPARE(shown[0].toMap()["globs"], QStringList("*.png"));
        QCOMPARE(portal.request()["filter"], 0);
        const int first = portal.request()["id"].toInt();
        portal.answer(first, {"/tmp/a b#.txt"}, 1);
        QTRY_VERIFY(open.isFinished());
        QVERIFY2(!open.isError(), qPrintable(open.error().message()));
        QCOMPARE(open.argumentAt<0>(), 0u);
        QCOMPARE(open.argumentAt<1>()["uris"], QStringList("file:///tmp/a%20b%23.txt"));
        QCOMPARE(open.argumentAt<1>()["current_filter"].value<QDBusArgument>().currentSignature(), "(sa(us))");

        // The next one was waiting.
        QTRY_COMPARE(portal.request()["kind"], "save");
        QCOMPARE(portal.request()["name"], "evil.txt");
        QCOMPARE(portal.request()["folder"], "/tmp");
        QCOMPARE(portal.request()["choices"].toList().size(), 0);
        portal.answer(first, {"/tmp/late"});
        QVERIFY(!portal.request().isEmpty());
        // The program doesn't want it any more.
        client.asyncCall(QDBusMessage::createMethodCall({}, "/org/freedesktop/portal/desktop/request/2", "org.freedesktop.impl.portal.Request", "Close"));
        QTRY_VERIFY(save.isFinished());
        QCOMPARE(save.argumentAt<0>(), 2u);
        QCOMPARE(portal.request(), QVariantMap());
    }
};
QTEST_GUILESS_MAIN(FilesTest)
#include "test.moc"
