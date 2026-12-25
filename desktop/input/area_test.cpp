#include "KeyReader.h"
#include "PadArea.h"

#include <QQuickWindow>
#include <QtTest>
#include <qpa/qwindowsysteminterface.h>

#include <linux/input-event-codes.h>

static QList<std::pair<int, bool>> sent;

namespace {

// In place of the compositor.
class Output : public InputSink {
public:
    void key(int code, bool pressed) override { sent.append({code, pressed}); }
    void move(qreal, qreal) override {}
    void button(int, bool) override {}
    void scroll(qreal, qreal) override {}
};

class Area : public PadArea {
public:
    explicit Area(QQuickItem *parent) : PadArea(parent) {
        setProperty("words", WORDS);
        componentComplete();
    }
};

} // namespace

// Fingers on the whole way through Qt.
class AreaTest : public QObject {
    Q_OBJECT

private slots:
    void init() {
        sent.clear();
        m_window = std::make_unique<QQuickWindow>();
        m_window->resize(496, 432);
        m_area = new Area(m_window->contentItem());
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&m_output));
        m_area->setSize(m_window->size());
        m_window->show();
        QVERIFY(QTest::qWaitForWindowExposed(m_window.get()));
    }

    void cleanup() {
        delete m_area;
        m_window.reset();
    }

    void overlappingKeys() {
        touch().press(0, key("t"));
        touch().stationary(0).press(1, key("h"));
        touch().release(0, key("t")).stationary(1);
        touch().release(1, key("h"));
        QCOMPARE(typed(), "th");
    }

    // A finger can still be down when the keys go somewhere else.
    void anotherOutput() {
        KeyReader reader;
        QString text;
        connect(&reader, &KeyReader::typed, this, [&text](const QString &typed) { text += typed; });
        touch().press(0, key("t"));
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&reader));
        touch().stationary(0).press(1, key("h"));
        touch().release(0, key("t")).release(1, key("h"));
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&m_output));
        touch().press(0, key("e"));
        touch().release(0, key("e"));
        QCOMPARE(typed(), "te");
        QCOMPARE(text, "h");
    }

    void keysOfTheReader() {
        QString text;
        for (int code : {KEY_1, KEY_0, KEY_Q, KEY_P, KEY_A, KEY_L, KEY_Z, KEY_M, KEY_DOT, KEY_SPACE, KEY_TAB, KEY_LEFTSHIFT, KEY_F1})
            text += KeyReader::character(code);
        QCOMPARE(text, "10qpalzm. ");
    }

    // Both thumbs in one report of the panel.
    void oneLandsAsAnotherLifts() {
        touch().press(0, key("t"));
        touch().release(0, key("t")).press(1, key("h"));
        touch().press(0, key("e")).release(1, key("h"));
        touch().release(0, key("e"));
        QCOMPARE(typed(), "the");
    }

    void shiftAsAnotherLifts() {
        touch().press(0, key("t"));
        touch().release(0, key("t")).press(1, key("Shift"));
        touch().release(1, key("Shift"));
        QVERIFY(m_area->shift());
        touch().press(0, key("h"));
        touch().release(0, key("h"));
        QVERIFY(!m_area->shift());
    }

    void sameKeyWithBothThumbs() {
        touch().press(0, key("l"));
        touch().stationary(0).press(1, key("l"));
        touch().release(0, key("l")).stationary(1);
        touch().release(1, key("l"));
        QCOMPARE(typed(), "ll");
    }

    // The panel missed the first lift.
    void fingerThatJumpsIsAnother() {
        touch().press(0, key("t"));
        touch().move(0, key("t") + QPoint(3, 2));
        touch().move(0, key("h"));
        touch().move(0, key("e"));
        touch().release(0, key("e"));
        QCOMPARE(typed(), "the");
    }

    void slidingFingerTypesOnce() {
        touch().press(0, key("t"));
        for (int i = 1; i <= 20; i++)
            touch().move(0, key("t") + (key("h") - key("t")) * i / 20);
        touch().release(0, key("h"));
        QCOMPARE(typed(), "t");
    }

    // The panel missed the last lift.
    void keyGoesUpWithoutTheFinger() {
        touch().press(0, key("t"));
        QTRY_VERIFY(!m_area->typing());
        QCOMPARE(typed(), "t");
        QVERIFY(!lit("t"));
        // The panel has the next finger at the same place in its list.
        touch().move(0, key("h"));
        touch().release(0, key("h"));
        QCOMPARE(typed(), "th");
    }

    void nextLetterTakesOver() {
        touch().press(0, key("t"));
        touch().stationary(0).press(1, key("t"));
        touch().stationary(0).release(1, key("t"));
        QCOMPARE(typed(), "tt");
        QVERIFY(!lit("t"));
        touch().release(0, key("t"));
        QCOMPARE(typed(), "tt");
    }

    void heldShiftStays() {
        touch().press(0, key("Shift"));
        touch().stationary(0).press(1, key("t"));
        touch().stationary(0).release(1, key("t"));
        QVERIFY(lit("Shift"));
        touch().release(0, key("Shift"));
        QVERIFY(!lit("Shift"));
    }

    void cancelledTouch() {
        touch().press(0, key("t"));
        QWindowSystemInterface::handleTouchCancelEvent(m_window.get(), m_device.get());
        QCoreApplication::processEvents();
        QCOMPARE(typed(), "t");
        QVERIFY(!lit("t"));
    }

    void typingEndsAfterTheLastKey() {
        touch().press(0, key("t"));
        QVERIFY(m_area->typing());
        touch().release(0, key("t"));
        QVERIFY(m_area->typing());
        QTRY_VERIFY(!m_area->typing());
    }

private:
    QTest::QTouchEventSequence touch() { return QTest::touchEvent(m_window.get(), m_device.get()); }

    QPoint key(const QString &label) const {
        for (const QVariant &key : m_area->keys()) {
            const QVariantMap map = key.toMap();
            if (map["label"] == label)
                return QRectF(map["x"].toReal(), map["y"].toReal(), map["width"].toReal(), map["height"].toReal()).center().toPoint();
        }
        return {};
    }

    bool lit(const QString &label) const {
        const QVariantList keys = m_area->keys();
        for (int i = 0; i < keys.size(); i++)
            if (keys[i].toMap()["label"] == label)
                return m_area->isActive(i, 0);
        return false;
    }

    // What programs make of it, and "?" for a key that was already down.
    static QString typed() {
        static const QHash<int, QChar> letters = {{KEY_T, 't'}, {KEY_H, 'h'}, {KEY_E, 'e'}, {KEY_L, 'l'}};
        QString text;
        QSet<int> down;
        for (const auto &[code, pressed] : std::as_const(sent)) {
            if (pressed)
                text += down.contains(code) ? QChar('?') : letters.value(code);
            pressed ? (void)down.insert(code) : (void)down.remove(code);
        }
        return down.isEmpty() ? text : text + " still down";
    }

    std::unique_ptr<QPointingDevice> m_device{QTest::createTouchDevice()};
    Output m_output;
    std::unique_ptr<QQuickWindow> m_window;
    Area *m_area = nullptr;
};

int main(int argc, char **argv) {
    // Otherwise Qt drops all but the last of the moves between two pictures.
    qputenv("QML_NO_TOUCH_COMPRESSION", "1");
    QGuiApplication app(argc, argv);
    AreaTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "area_test.moc"
