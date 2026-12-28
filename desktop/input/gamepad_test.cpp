#include "Gamepad.h"

#include <QProcess>
#include <QTemporaryDir>
#include <QtTest>

#include <fcntl.h>
#include <linux/input.h>
#include <sys/stat.h>
#include <unistd.h>

// A pipe in place of a controller's file. Who has it open is looked up for real.
class GamepadTest : public QObject {
    Q_OBJECT

private slots:
    void init() {
        m_root = std::make_unique<QTemporaryDir>();
        QDir root(m_root->path());
        QVERIFY(root.mkpath("dev/input") && root.mkpath("class"));
        m_keys.clear();
        m_scrolled = m_moved = {};
        m_asked.clear();
        plugIn();
        m_gamepad = std::make_unique<Gamepad>(root.filePath("class"), root.filePath("dev"));
        connect(m_gamepad.get(), &Gamepad::key, this, [this](int code, bool pressed) { m_keys.append({code, pressed}); });
        connect(m_gamepad.get(), &Gamepad::scrolled, this, [this](qreal dx, qreal dy) { m_scrolled += QPointF(dx, dy); });
        connect(m_gamepad.get(), &Gamepad::moved, this, [this](qreal dx, qreal dy) { m_moved += QPointF(dx, dy); });
        connect(m_gamepad.get(), &Gamepad::button, this, [this](int code, bool pressed) { m_keys.append({code, pressed}); });
        connect(m_gamepad.get(), &Gamepad::asked, this, [this](const QString &what) { m_asked.append(what); });
        openPipe();
    }

    void cleanup() {
        m_gamepad.reset();
        close(m_pipe);
        m_pipe = -1;
    }

    void buttons() {
        send(EV_KEY, BTN_SOUTH, 1);
        send(EV_KEY, BTN_SOUTH, 0);
        send(EV_KEY, BTN_EAST, 1);
        send(EV_KEY, BTN_EAST, 0);
        // The left one of an Xbox controller.
        send(EV_KEY, BTN_NORTH, 1);
        send(EV_KEY, BTN_NORTH, 0);
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}, {KEY_ENTER, false}, {KEY_ESC, true}, {KEY_ESC, false},
                                   {KEY_TAB, true}, {KEY_TAB, false}}));
        QCOMPARE(m_asked, QStringList());
        m_keys.clear();
        send(EV_ABS, ABS_HAT0X, -1);
        send(EV_ABS, ABS_HAT0X, 1);
        send(EV_ABS, ABS_HAT0Y, 1);
        send(EV_ABS, ABS_HAT0X, 0);
        send(EV_ABS, ABS_HAT0Y, 0);
        QTRY_COMPARE(m_keys, (Keys{{KEY_LEFT, true}, {KEY_LEFT, false}, {KEY_RIGHT, true}, {KEY_DOWN, true},
                                   {KEY_RIGHT, false}, {KEY_DOWN, false}}));
    }

    void stick() {
        // It never rests in the exact middle.
        send(EV_ABS, ABS_RY, 3000);
        QTest::qWait(100);
        QCOMPARE(m_scrolled, QPointF());
        QElapsedTimer clock;
        clock.start();
        send(EV_ABS, ABS_RY, 32767);
        QTRY_VERIFY(m_scrolled.y() > 300);
        QVERIFY2(clock.elapsed() > 150, "it is too fast");
        QCOMPARE(m_scrolled.x(), 0);
        send(EV_ABS, ABS_RY, 0);
        QTest::qWait(50);
        const QPointF end = m_scrolled;
        QTest::qWait(50);
        QCOMPARE(m_scrolled, end);
        send(EV_ABS, ABS_RX, -20000);
        QTRY_VERIFY(m_scrolled.x() < -20);
        QCOMPARE(m_scrolled.y(), end.y());
    }

    void mouse() {
        send(EV_ABS, ABS_X, 2500);
        QTest::qWait(100);
        QCOMPARE(m_moved, QPointF());
        // Half way, it is still slow enough to aim: about 200 pixels a second.
        send(EV_ABS, ABS_X, 16384);
        QElapsedTimer clock;
        clock.start();
        QTRY_VERIFY(m_moved.x() > 40);
        QVERIFY2(clock.elapsed() > 140, "it is too fast");
        m_moved = {};
        send(EV_ABS, ABS_X, 32767);
        send(EV_ABS, ABS_Y, -32768);
        QTRY_VERIFY(m_moved.x() > 50);
        QVERIFY(m_moved.y() < -40);
        QCOMPARE(m_scrolled, QPointF());
        send(EV_ABS, ABS_X, 0);
        send(EV_ABS, ABS_Y, 0);

        // Not again while it trembles around the middle.
        for (int value : {20, 140, 100, 130, 40, 0})
            send(EV_ABS, ABS_RZ, value);
        send(EV_ABS, ABS_Z, 255);
        send(EV_ABS, ABS_Z, 0);
        QTRY_COMPARE(m_keys, (Keys{{BTN_LEFT, true}, {BTN_LEFT, false}, {BTN_RIGHT, true}, {BTN_RIGHT, false}}));
    }

    void shell() {
        for (int code : {BTN_WEST, BTN_TL, BTN_TR, BTN_SELECT, BTN_MODE}) {
            send(EV_KEY, code, 1);
            send(EV_KEY, code, 0);
        }
        QTRY_COMPARE(m_asked, (QStringList{"apps", "previous", "next", "overview", "home"}));
        QCOMPARE(m_keys, Keys());
    }

    void back() {
        // What InputPlumber makes of it.
        send(EV_KEY, BTN_MODE, 1);
        send(EV_KEY, BTN_SOUTH, 1);
        send(EV_KEY, BTN_SOUTH, 0);
        send(EV_KEY, BTN_MODE, 0);
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}}));
        QCOMPARE(m_asked, QStringList("back"));
    }

    void hold() {
        send(EV_KEY, BTN_START, 1);
        QTest::qWait(200);
        send(EV_KEY, BTN_START, 0);
        QTest::qWait(700);
        QCOMPARE(m_asked, QStringList());
        send(EV_KEY, BTN_START, 1);
        QTRY_COMPARE(m_asked, QStringList("close"));
        QTest::qWait(900);
        QCOMPARE(m_asked, QStringList("close"));
    }

    void games() {
        send(EV_KEY, BTN_SOUTH, 1);
        send(EV_ABS, ABS_RY, 32767);
        QTRY_VERIFY(m_scrolled.y() > 0);
        QProcess game;
        start(game, "sh");
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}, {KEY_ENTER, false}}));
        const QPointF end = m_scrolled;
        QTest::qWait(300);
        QCOMPARE(m_scrolled, end);

        // Pages may look at the controller, so only a full-screen one keeps it.
        m_gamepad->setBrowsing(true);
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys.size(), 3);
        m_gamepad->setBrowsing(false);
        QTRY_COMPARE(m_keys.size(), 4);

        game.kill();
        game.waitForFinished();
        QTRY_VERIFY(listening());
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys.size(), 5);
    }

    void steam() {
        // Its own controls for the desktop go on in a browser.
        m_gamepad->setBrowsing(true);
        QVERIFY(QFile::copy(QStandardPaths::findExecutable("sleep"), m_root->filePath("steam")));
        QProcess steam;
        start(steam, m_root->filePath("steam"));
        QTest::qWait(500);
        send(EV_KEY, BTN_SOUTH, 1);
        QTest::qWait(100);
        QCOMPARE(m_keys, Keys());
        steam.kill();
        steam.waitForFinished();
        // It still finds what nobody has read.
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}}));
    }

    void comesAndGoes() {
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys.size(), 1);
        // The pipe ends, like a controller that is unplugged.
        close(m_pipe);
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}, {KEY_ENTER, false}}));
        QVERIFY(QFile::remove(file()) && QDir(m_root->filePath("class/event7")).removeRecursively());
        QTest::qWait(300);
        plugIn();
        openPipe();
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys.size(), 3);
    }

    void lostEvents() {
        send(EV_KEY, BTN_SOUTH, 1);
        send(EV_SYN, SYN_DROPPED, 0, false);
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys, (Keys{{KEY_ENTER, true}, {KEY_ENTER, false}}));
        send(EV_KEY, BTN_SOUTH, 1);
        QTRY_COMPARE(m_keys.size(), 3);
    }

private:
    using Keys = QList<std::pair<int, bool>>;

    QString file() const { return m_root->filePath("dev/input/event7"); }

    void describe(const QString &name, const QByteArray &text) {
        QFile file(m_root->filePath(name));
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(text);
    }

    // Like InputPlumber's Xbox controller, and a mouse beside it.
    void plugIn() {
        const QDir root(m_root->path());
        for (const auto &[event, keys, axes] : {std::tuple("event7", "7fff000000000000 0 0 0 0\n", "3003f\n"),
                                                std::tuple("event8", "70000 0 0 0 0\n", "0\n")}) {
            const QString device = QString("devices/virtual/input/") + event;
            QVERIFY(root.mkpath(device + "/capabilities") && root.mkpath(QString("class/") + event));
            describe(device + "/capabilities/key", keys);
            describe(device + "/capabilities/abs", axes);
            QFile::link(root.filePath(device), root.filePath(QString("class/%1/device").arg(event)));
        }
        QCOMPARE(mkfifo(QFile::encodeName(file()).constData(), 0600), 0);
    }

    // Fails while nobody reads it.
    bool listening() {
        const int fd = open(QFile::encodeName(file()).constData(), O_WRONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd >= 0)
            close(fd);
        return fd >= 0;
    }

    void openPipe() {
        QTRY_VERIFY(listening());
        m_pipe = open(QFile::encodeName(file()).constData(), O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    }

    void start(QProcess &process, const QString &program) {
        process.setStandardInputFile(QProcess::nullDevice());
        const QString command = program == "sh" ? QString("exec sleep 1000 3<>'%1'").arg(file())
                                                : QString("exec '%1' 1000 3<>'%2'").arg(program, file());
        process.start("sh", {"-c", command});
        QVERIFY(process.waitForStarted());
    }

    void send(int type, int code, int value, bool complete = true) {
        input_event events[2] = {};
        events[0].type = type;
        events[0].code = code;
        events[0].value = value;
        const size_t size = sizeof(input_event) * (complete ? 2 : 1);
        QCOMPARE(write(m_pipe, events, size), static_cast<ssize_t>(size));
    }

    std::unique_ptr<QTemporaryDir> m_root;
    std::unique_ptr<Gamepad> m_gamepad;
    int m_pipe = -1;
    Keys m_keys;
    QPointF m_scrolled, m_moved;
    QStringList m_asked;
};

QTEST_GUILESS_MAIN(GamepadTest)
#include "gamepad_test.moc"
