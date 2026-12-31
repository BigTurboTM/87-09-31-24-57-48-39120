#include "KeyReader.h"
#include "PadArea.h"

#include <QQuickWindow>
#include <QStandardPaths>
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
        QTRY_COMPARE(typed(), "th");
    }

    // A finger can still be down when the keys go somewhere else.
    void anotherOutput() {
        KeyReader reader;
        QString text;
        connect(&reader, &KeyReader::typed, this, [&text](const QString &typed) { text += typed; });
        touch().press(0, key("t"));
        // Held long enough to be typed.
        QTRY_COMPARE(typed(), "t still down");
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&reader));
        QCOMPARE(typed(), "t");
        touch().stationary(0).press(1, key("h"));
        touch().release(0, key("t")).release(1, key("h"));
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&m_output));
        touch().press(0, key("e"));
        touch().release(0, key("e"));
        QTRY_COMPARE(typed(), "te");
        QTRY_COMPARE(text, "h");
    }

    // Enter in the search for apps opens one, and the next key is for that one.
    void enterEndsTheSearch() {
        KeyReader reader;
        int entered = 0;
        connect(&reader, &KeyReader::entered, this, [this, &entered]() {
            entered++;
            m_area->setProperty("output", QVariant::fromValue<InputSink *>(&m_output));
        });
        m_area->setProperty("output", QVariant::fromValue<InputSink *>(&reader));
        touch().press(0, key("Enter"));
        QTRY_COMPARE(entered, 1);
        touch().release(0, key("Enter"));
        tap(key("t"));
        QTRY_COMPARE(typed(), "t");
        QCOMPARE(entered, 1);
    }

    // The name of an app is no text to learn from or to correct.
    void suggestsNothing() {
        const auto count = [this]() { return m_area->property("suggestions").toList().size(); };
        touch().press(0, key("t"));
        touch().release(0, key("t"));
        QTRY_VERIFY(count() > 0);
        m_area->setProperty("corrects", false);
        QCOMPARE(count(), 0);
        touch().press(0, key("t"));
        touch().release(0, key("t"));
        QTest::qWait(300);
        QCOMPARE(count(), 0);
        m_area->setProperty("corrects", true);
        touch().press(0, key("t"));
        touch().release(0, key("t"));
        QTRY_VERIFY(count() > 0);
    }

    void keysOfTheReader() {
        QString text;
        for (int code : {KEY_1, KEY_0, KEY_Q, KEY_P, KEY_A, KEY_L, KEY_Z, KEY_M, KEY_DOT, KEY_SPACE, KEY_TAB, KEY_LEFTSHIFT, KEY_F1})
            text += KeyReader::character(code);
        QCOMPARE(text, "10qpalzm. ");
    }

    // Glass in place of the letters, which go away in the same picture. There is no key at `between`.
    void panes() {
        const QRectF pane = m_area->letters();
        const QPoint between(pane.x() + pane.width() / 2, pane.top() + 10);
        const auto covered = [&]() { return qAlpha(m_area->shape().convertToFormat(QImage::Format_ARGB32).pixel(between)) > 0; };
        QTRY_VERIFY(!m_area->shape().isNull());
        QSignalSpy shaped(m_area, &PadArea::shaped);
        m_area->setProperty("lettersHidden", true);
        m_area->setProperty("panes", QVariant::fromValue(QList<QRectF>{pane}));
        m_area->setProperty("paneRadius", 14);
        QTRY_VERIFY(covered());
        QCOMPARE(shaped.count(), 1);
        m_area->setProperty("panes", QVariant::fromValue(QList<QRectF>()));
        QTRY_VERIFY(!covered());
    }

    // For a PIN. A digit types itself right away, as there is no symbol to swipe for.
    void digits() {
        const auto count = [this]() { return m_area->property("suggestions").toList().size(); };
        touch().press(0, key("t"));
        touch().release(0, key("t"));
        QTRY_VERIFY(count() > 0);
        QTRY_COMPARE(typed(), "t");
        const QPoint bar = m_area->bar().center().toPoint();
        sent.clear();
        m_area->setProperty("corrects", false);
        m_area->setProperty("digits", true);
        for (const QVariant &map : m_area->keys())
            QCOMPARE(map.toMap()["symbol"].toString(), "");
        QCOMPARE(key("5").x(), int(m_area->letters().center().x()));
        touch().press(0, key("5"));
        QCOMPARE(sent, (QList<std::pair<int, bool>>{{KEY_5, true}}));
        touch().move(0, key("5") + QPoint(0, 20));
        touch().release(0, key("5") + QPoint(0, 20));
        touch().press(0, bar);
        touch().release(0, bar);
        for (const char *name : {"0", "Bksp", "Enter"}) {
            touch().press(0, key(name));
            touch().release(0, key(name));
        }
        QList<int> down;
        for (const auto &[code, pressed] : sent)
            if (pressed)
                down.append(code);
        QCOMPARE(down, (QList<int>{KEY_5, KEY_0, KEY_BACKSPACE, KEY_ENTER}));
        QCOMPARE(count(), 0);
        sent.clear();
        m_area->setProperty("digits", false);
        touch().press(0, key("h"));
        touch().release(0, key("h"));
        QTRY_COMPARE(typed(), "h");
    }

    // Both thumbs in one report of the panel.
    void oneLandsAsAnotherLifts() {
        touch().press(0, key("t"));
        touch().release(0, key("t")).press(1, key("h"));
        touch().press(0, key("e")).release(1, key("h"));
        touch().release(0, key("e"));
        QTRY_COMPARE(typed(), "the");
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
        QTRY_COMPARE(typed(), "ll");
    }

    // The panel missed the first lift.
    void fingerThatJumpsIsAnother() {
        touch().press(0, key("t"));
        touch().move(0, key("t") + QPoint(3, 2));
        touch().move(0, key("h"));
        touch().move(0, key("e"));
        touch().release(0, key("e"));
        QTRY_COMPARE(typed(), "the");
    }

    void slidingFingerTypesOnce() {
        touch().press(0, key("t"));
        for (int i = 1; i <= 20; i++)
            touch().move(0, key("t") + (key("h") - key("t")) * i / 20);
        touch().release(0, key("h"));
        QTRY_COMPARE(typed(), "t");
    }

    // The panel missed the last lift.
    void keyGoesUpWithoutTheFinger() {
        touch().press(0, key("t"));
        QTRY_VERIFY(!m_area->typing());
        QTRY_COMPARE(typed(), "t");
        QVERIFY(!lit("t"));
        // The panel has the next finger at the same place in its list.
        touch().move(0, key("h"));
        touch().release(0, key("h"));
        QTRY_COMPARE(typed(), "th");
    }

    void nextLetterTakesOver() {
        touch().press(0, key("t"));
        touch().stationary(0).press(1, key("t"));
        touch().stationary(0).release(1, key("t"));
        QTRY_COMPARE(typed(), "tt");
        QVERIFY(!lit("t"));
        touch().release(0, key("t"));
        QTRY_COMPARE(typed(), "tt");
    }

    void heldShiftStays() {
        touch().press(0, key("Shift"));
        touch().stationary(0).press(1, key("t"));
        touch().stationary(0).release(1, key("t"));
        QVERIFY(lit("Shift"));
        touch().release(0, key("Shift"));
        QVERIFY(!lit("Shift"));
    }

    // The letter waits for the lift, or for the end of the wait.
    void letterIsTypedOnce() {
        touch().press(0, key("t"));
        QVERIFY(sent.isEmpty());
        QVERIFY(lit("t"));
        touch().release(0, key("t"));
        QCOMPARE(sent.size(), 1);
        QTRY_COMPARE(typed(), "t");
        QTest::qWait(300);
        QCOMPARE(typed(), "t");
    }

    void heldLetterStaysDown() {
        touch().press(0, key("t"));
        QTRY_COMPARE(typed(), "t still down");
        QTest::qWait(100);
        touch().release(0, key("t"));
        QCOMPARE(typed(), "t");
    }

    void swipeDownTypesTheSymbol() {
        touch().press(0, key("t"));
        for (int i = 1; i <= 5; i++)
            touch().move(0, key("t") + QPoint(0, 5 * i));
        QCOMPARE(m_area->swipeOn(slot("t"), 0), 1.0);
        touch().release(0, key("t") + QPoint(0, 25));
        QTRY_COMPARE(typed(), "5");
    }

    // The panel is read so slowly that there is only one step.
    void quickSwipe() {
        touch().press(0, key("t"));
        touch().move(0, key("t") + QPoint(4, 40));
        touch().move(0, key("t") + QPoint(6, 70));
        touch().release(0, key("t") + QPoint(6, 70));
        QTRY_COMPARE(typed(), "5");
    }

    // That is another finger again.
    void jumpToTheKeyBelow() {
        touch().press(0, key("t"));
        touch().move(0, key("g"));
        touch().release(0, key("g"));
        QTRY_COMPARE(typed(), "tg");
    }

    void smallRollIsNoSwipe() {
        touch().press(0, key("t"));
        touch().move(0, key("t") + QPoint(1, 4));
        touch().release(0, key("t") + QPoint(2, 8));
        QTRY_COMPARE(typed(), "t");
    }

    // The next letter ends the wait, so the order stays.
    void nextLetterEndsASwipe() {
        touch().press(0, key("t"));
        touch().move(0, key("t") + QPoint(0, 5));
        touch().move(0, key("t") + QPoint(0, 25));
        touch().stationary(0).press(1, key("h"));
        touch().release(0, key("t") + QPoint(0, 25)).stationary(1);
        touch().release(1, key("h"));
        QTRY_COMPARE(typed(), "5h");
    }

    void spaceEndsTheWait() {
        touch().press(0, key("t"));
        touch().stationary(0).press(1, key("Space"));
        touch().release(0, key("t")).stationary(1);
        touch().release(1, key("Space"));
        QTRY_COMPARE(typed(), "t ");
    }

    void swipeWithoutALift() {
        touch().press(0, key("t"));
        for (int i = 1; i <= 5; i++)
            touch().move(0, key("t") + QPoint(0, 5 * i));
        QTRY_COMPARE(typed(), "5");
        QVERIFY(!lit("t"));
    }

    void shortcutsDoNotWait() {
        touch().press(0, key("Ctrl"));
        touch().stationary(0).press(1, key("t"));
        QCOMPARE(sent.size(), 2);
        touch().stationary(0).release(1, key("t"));
        touch().release(0, key("Ctrl"));
    }

    void suggestionGoesOnWithTheWord() {
        const QRectF bar = m_area->bar();
        for (const char *letter : {"t", "h"}) {
            touch().press(0, key(letter));
            touch().release(0, key(letter));
        }
        QTRY_VERIFY(!m_area->suggestions().isEmpty() && m_area->suggestions().first().toMap()["label"] == "the");
        const QPoint first = (bar.topLeft() + QPointF(bar.width() / 6, bar.height() / 2)).toPoint();
        touch().press(0, first);
        touch().release(0, first);
        QTRY_COMPARE(typed(), "the ");
    }

    // Overlapping thumbs again.
    void letterRightAfterASuggestion() {
        const QRectF bar = m_area->bar();
        for (const char *letter : {"t", "h"}) {
            touch().press(0, key(letter));
            touch().release(0, key(letter));
        }
        QTRY_VERIFY(!m_area->suggestions().isEmpty() && m_area->suggestions().first().toMap()["label"] == "the");
        const QPoint first = (bar.topLeft() + QPointF(bar.width() / 6, bar.height() / 2)).toPoint();
        touch().press(0, first);
        touch().stationary(0).press(1, key("t"));
        touch().release(0, first).stationary(1);
        touch().release(1, key("t"));
        QTRY_COMPARE(typed(), "the t");
    }

    void cancelledWait() {
        touch().press(0, key("t"));
        QWindowSystemInterface::handleTouchCancelEvent(m_window.get(), m_device.get());
        QTest::qWait(300);
        QVERIFY(sent.isEmpty());
        QVERIFY(!lit("t"));
    }

    void cancelledTouch() {
        touch().press(0, key("t"));
        QTRY_COMPARE(sent.size(), 1);
        QWindowSystemInterface::handleTouchCancelEvent(m_window.get(), m_device.get());
        QTRY_COMPARE(typed(), "t");
        QVERIFY(!lit("t"));
    }

    // Between two letters, the word says which one is meant.
    void betweenTwoLetters() {
        const auto between = [this](const char *left, const char *right, qreal share) {
            return (bounds(left).center() * (1 - share) + bounds(right).center() * share).toPoint();
        };
        QTRY_VERIFY(!m_area->property("suggestions").toList().isEmpty());
        tap(key("t"));
        QTRY_COMPARE(typed(), "t");
        // A little nearer to J, but no word goes on like that.
        tap(between("h", "j", 0.54));
        QTRY_COMPARE(typed(), "th");
        // The middle of a key is only for its own letter.
        tap(between("e", "w", 0.15));
        QTRY_COMPARE(typed(), "the");
        // A symbol is the one under the finger.
        sent.clear();
        const QPoint at = between("h", "j", 0.54);
        touch().press(0, key("Space"));
        touch().release(0, key("Space"));
        tap(key("t"));
        touch().press(0, at);
        for (int y = 5; y <= 40; y += 5)
            touch().move(0, at + QPoint(0, y));
        touch().release(0, at + QPoint(0, 40));
        QTRY_VERIFY(pressed().contains(KEY_0));
        QVERIFY(!pressed().contains(KEY_H) && !pressed().contains(KEY_9));
    }

    // Suggestions are only on the strip while typing, and the letters are where they always are.
    void strip() {
        const QRectF t = bounds("t");
        const qreal padWidth = m_area->trackpad().width();
        const auto suggesting = [this]() { return m_area->property("suggesting").toBool(); };
        QVERIFY(suggesting() && m_area->strip().isEmpty());
        m_area->setProperty("hasStrip", true);
        QCOMPARE(bounds("t"), t);
        QCOMPARE(m_area->trackpad().width(), padWidth);
        QCOMPARE(m_area->strip(), QRectF(0, 0, 496, 48));
        QVERIFY(m_area->trackpad().top() > 48 && m_area->trackpad().bottom() < m_area->letters().top());
        QVERIFY(!suggesting());

        QSignalSpy tapped(m_area, &PadArea::stripTapped), slid(m_area, &PadArea::stripSlid), left(m_area, &PadArea::stripLeft);
        QSignalSpy action(m_area, &PadArea::action);
        tap(QPoint(300, 30));
        QCOMPARE(tapped.count(), 1);
        QCOMPARE(tapped.takeFirst().first().toReal(), 300);
        // Close is right below.
        tap(QPoint(460, 54));
        QCOMPARE(tapped.count(), 1);
        QCOMPARE(action.count(), 0);
        tapped.clear();

        slideAlong(QPoint(300, 24), -100);
        QCOMPARE(slid.last().first().toReal(), -100);
        QCOMPARE(left.count(), 1);
        QCOMPARE(tapped.count(), 0);

        tap(key("t"));
        tap(key("h"));
        QTRY_COMPARE(typed(), "th");
        QTRY_VERIFY(suggesting() && m_area->suggestions().first().toMap()["label"] == "the");
        const QRectF bar = m_area->bar();
        const QPoint first = (bar.topLeft() + QPointF(bar.width() / 6, bar.height() / 2)).toPoint();
        // A finger that slides chooses no word.
        left.clear();
        slideAlong(first, 60);
        QCOMPARE(left.count(), 1);
        QVERIFY(!suggesting());
        QCOMPARE(typed(), "th");
        // Nor does one after they are gone.
        tap(first);
        QCOMPARE(tapped.count(), 1);
        QCOMPARE(typed(), "th");
        tapped.clear();
        tap(key("e"));
        QTRY_COMPARE(typed(), "the");
        QTRY_VERIFY(suggesting() && !m_area->suggestions().isEmpty());
        sent.clear();
        tap(first);
        QTRY_VERIFY(!pressed().isEmpty());
        QCOMPARE(tapped.count(), 0);
        QVERIFY(suggesting());
        QTRY_VERIFY_WITH_TIMEOUT(!suggesting(), 4000);
    }

    // The next letter lands before the finger on the suggestion lifts.
    void letterRightAfterASuggestionOnTheStrip() {
        m_area->setProperty("hasStrip", true);
        QSignalSpy tapped(m_area, &PadArea::stripTapped);
        tap(key("t"));
        tap(key("h"));
        QTRY_VERIFY(!m_area->suggestions().isEmpty() && m_area->suggestions().first().toMap()["label"] == "the");
        const QPoint first(130, 24);
        touch().press(0, first);
        touch().stationary(0).press(1, key("t"));
        touch().release(0, first).stationary(1);
        touch().release(1, key("t"));
        QTRY_COMPARE(typed(), "the t");
        QCOMPARE(tapped.count(), 0);
    }

    void stripAndSymbols() {
        m_area->setProperty("hasStrip", true);
        tap(key("123"));
        QVERIFY(m_area->strip().isEmpty());
        QVERIFY(bounds("F1").bottom() < m_area->trackpad().top());
        tap(key("F1"));
        QCOMPARE(pressed(), (QList<int>{KEY_F1}));
        // Something in place of the letters leaves room for it again.
        m_area->setProperty("lettersHidden", true);
        QVERIFY(!m_area->strip().isEmpty());
        QCOMPARE(bounds("F1"), QRectF());
    }

    void smallKeyboard() {
        m_window->resize(392, 252);
        m_area->setSize(m_window->size());
        m_area->setProperty("small", true);
        QVERIFY(m_area->trackpad().isEmpty());
        // As drawn: every key can be hit, and nothing is outside or on something else.
        const auto check = [this](int count) {
            const QVariantList keys = m_area->keys();
            QCOMPARE(keys.size(), count);
            QList<QRectF> all;
            for (const QVariant &key : keys) {
                const QRectF at = toRect(key.toMap());
                QVERIFY(QRectF(0, 14, 392, 238).contains(at));
                QVERIFY(at.width() > 30 && at.height() > 28);
                for (const QRectF &other : std::as_const(all))
                    QVERIFY(!at.intersects(other));
                all.append(at);
            }
        };
        check(35);
        QVERIFY(bounds("q").width() >= 34 && bounds("q").height() >= 46);
        QVERIFY(m_area->bar().right() <= 392 - 40 && m_area->bar().bottom() < bounds("q").top());
        tap(key("t"));
        tap(key("h"));
        tap(key("e"));
        QTRY_COMPARE(typed(), "the");
        QTRY_VERIFY(!m_area->property("suggestions").toList().isEmpty());
        // The handle is above the bar.
        tap(QPoint(100, 6));
        QCOMPARE(typed(), "the");
        // A swipe down for a symbol.
        sent.clear();
        const QPoint at = key("g");
        touch().press(0, at);
        for (int y = 4; y <= 24; y += 4)
            touch().move(0, at + QPoint(0, y));
        touch().release(0, at + QPoint(0, 24));
        QTRY_COMPARE(pressed(), (QList<int>{KEY_LEFTSHIFT, KEY_8}));
        tap(key("123"));
        check(41);
        QVERIFY(m_area->bar().isEmpty());
        sent.clear();
        tap(key("Tab"));
        tap(key("Up"));
        QCOMPARE(pressed().first(), KEY_TAB);
        tap(key("abc"));
        check(35);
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

    void slideAlong(QPoint at, int way) {
        touch().press(0, at);
        for (int i = 1; i <= 10; i++)
            touch().move(0, at + QPoint(way * i / 10, 0));
        touch().release(0, at + QPoint(way, 0));
    }

    void tap(QPoint at) {
        touch().press(0, at);
        touch().release(0, at);
    }

    static QRectF toRect(const QVariantMap &map) {
        return {map["x"].toReal(), map["y"].toReal(), map["width"].toReal(), map["height"].toReal()};
    }
    QRectF bounds(const QString &label) const {
        for (const QVariant &key : m_area->keys()) {
            const QVariantMap map = key.toMap();
            if (map["label"].toString() == (label == "Space" ? QString() : label == "Up" ? QString(QChar(0x2191)) : label))
                return toRect(map);
        }
        return {};
    }
    QPoint key(const QString &label) const { return bounds(label).center().toPoint(); }

    static QList<int> pressed() {
        QList<int> codes;
        for (const auto &[code, down] : std::as_const(sent))
            if (down)
                codes.append(code);
        return codes;
    }

    int slot(const QString &label) const {
        const QVariantList keys = m_area->keys();
        for (int i = 0; i < keys.size(); i++)
            if (keys[i].toMap()["label"] == label)
                return i;
        return -1;
    }
    bool lit(const QString &label) const { return m_area->isActive(slot(label), 0); }

    // What programs make of it, and "?" for a key that was already down.
    static QString typed() {
        static const QHash<int, QChar> letters = {{KEY_T, 't'}, {KEY_H, 'h'}, {KEY_E, 'e'}, {KEY_L, 'l'}, {KEY_G, 'g'}, {KEY_5, '5'}, {KEY_SPACE, ' '}};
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
    QStandardPaths::setTestModeEnabled(true);
    QGuiApplication app(argc, argv);
    AreaTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "area_test.moc"
