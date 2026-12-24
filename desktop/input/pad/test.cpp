#include "corrections.h"
#include "padkeyboard.h"
#include "reflection.h"
#include "trackpad.h"
#include "typedtext.h"
#include "wordfixer.h"

#include <QFile>
#include <QtTest>

namespace {

// Writes down what programs would get
class Recorder : public PadOutput
{
public:
    void key(int vk, bool down) override
    {
        sent << QString("%1%2").arg(down ? "+" : "-").arg(vk, 0, 16);
    }
    void moveMouse(int deltaX, int deltaY) override { moved += QPoint(deltaX, deltaY); }
    void mouseButton(Button button, bool down) override
    {
        sent << QString("%1button%2").arg(down ? "+" : "-").arg((int)button);
    }
    void scroll(int amount) override { scrolled += amount; }
    void scrollSideways(int amount) override { scrolledSideways += amount; }

    QStringList sent;
    QPoint moved;
    int scrolled = 0, scrolledSideways = 0;
};

// A text box
class Editor : public Recorder
{
public:
    void key(int vk, bool down) override
    {
        if (vk == PadKey::k_Shift) {
            shift = down;
        }
        else if (!down) {
            return;
        }
        else if (vk == 0x08) {
            text.remove(--cursor, 1);
        }
        else if (vk == 0x25 || vk == 0x27) {
            cursor += vk == 0x25 ? -1 : 1;
        }
        else {
            text.insert(cursor++, vk >= 'A' && vk <= 'Z' && !shift ? vk - 'A' + 'a' : vk);
        }
    }

    QByteArray text;
    int cursor = 0;
    bool shift = false;
};

}

class TestPad : public QObject
{
    Q_OBJECT

private:
    Recorder m_Output;
    std::unique_ptr<PadKeyboard> m_Keyboard;
    std::unique_ptr<TypedText> m_Typed;
    std::unique_ptr<WordFixer> m_Fixer;

    void press(const char* key) { m_Keyboard->press(PadKey::get(key)); }
    void release(const char* key) { m_Keyboard->release(PadKey::get(key)); }
    void tap(const char* key)
    {
        press(key);
        release(key);
    }

    void type(const char* key) { m_Typed->onKey(PadKey::get(key), false, false); }
    void write(const QString& text)
    {
        for (QChar c : text) {
            m_Typed->onKey(PadKey::get(c == ' ' ? QString("Space") : QString(c.toLower())), c.isUpper(), false);
        }
    }
    QByteArray lastWord() const
    {
        const auto words = m_Typed->finishedWords();
        return words.isEmpty() || !m_Typed->isLast(words.first()) ? QByteArray() : words.first().text;
    }

private slots:
    void initTestCase()
    {
        QFile words(WORDS);
        QVERIFY(words.open(QIODevice::ReadOnly));
        m_Fixer = std::make_unique<WordFixer>(&words);
    }

    void init()
    {
        m_Output = Recorder();
        m_Keyboard = std::make_unique<PadKeyboard>(&m_Output);
        m_Typed = std::make_unique<TypedText>();
    }

    // Keyboard

    void letterSendsDownAndUp()
    {
        tap("a");
        QCOMPARE(m_Output.sent, QStringList({ "+41", "-41" }));
    }

    void tappedModifierAppliesToTheNextKeyOnly()
    {
        tap("Ctrl");
        QVERIFY(m_Keyboard->isActive(PadKey::get("Ctrl")));
        tap("c");
        QVERIFY(!m_Keyboard->isActive(PadKey::get("Ctrl")));
        tap("v");
        QCOMPARE(m_Output.sent, QStringList({ "+a2", "+43", "-43", "-a2", "+56", "-56" }));
    }

    void tappedShiftDoesNotReachALetterTypedInOverlap()
    {
        tap("Shift");
        press("h");
        press("e");
        release("h");
        release("e");
        QCOMPARE(m_Output.sent, QStringList({ "+a0", "+48", "-a0", "+45", "-48", "-45" }));
    }

    void sameKeyWithBothThumbs()
    {
        Recorder output;
        PadKeyboard keyboard(&output);
        const PadKey* key = PadKey::get("l");
        keyboard.press(key);
        keyboard.press(key);
        keyboard.release(key);
        keyboard.release(key);
        QCOMPARE(output.sent, QStringList({ "+4c", "-4c", "+4c", "-4c" }));
    }

    void heldModifierStaysDownForSeveralKeys()
    {
        press("Alt");
        tap("Tab");
        tap("Tab");
        release("Alt");
        QCOMPARE(m_Output.sent, QStringList({ "+a4", "+9", "-9", "+9", "-9", "-a4" }));
    }

    void secondTapLetsTheModifierGo()
    {
        tap("Win");
        tap("Win");
        QCOMPARE(m_Output.sent, QStringList({ "+5b", "-5b" }));
        QVERIFY(!m_Keyboard->isActive(PadKey::get("Win")));
    }

    void modifiersCombine()
    {
        tap("Ctrl");
        tap("Shift");
        tap("Esc");
        QCOMPARE(m_Output.sent, QStringList({ "+a2", "+a0", "+1b", "-1b", "-a2", "-a0" }));
    }

    void symbolBringsItsOwnShift()
    {
        tap("!");
        QCOMPARE(m_Output.sent, QStringList({ "+a0", "+31", "-31", "-a0" }));
    }

    void releaseAllLeavesNothingDown()
    {
        press("Shift");
        press("a");
        tap("Ctrl");
        m_Keyboard->releaseAll();
        QStringList open;
        for (const QString& event : std::as_const(m_Output.sent)) {
            QString vk = event.mid(1);
            if (event.startsWith('+')) {
                open << vk;
            }
            else {
                open.removeOne(vk);
            }
        }
        QCOMPARE(open, QStringList());
        m_Output.sent.clear();
        release("a");
        release("Shift");
        QCOMPARE(m_Output.sent, QStringList());
    }

    void everyKeyOfTheLayoutExists()
    {
        for (bool symbols : { false, true }) {
            int keys = 0;
            for (const auto& row : PadLayout::rows(symbols)) {
                for (const auto& cell : row) {
                    QVERIFY(cell.weight > 0);
                    keys += cell.key != nullptr;
                }
            }
            QVERIFY(keys > 30);
        }
        for (const auto& column : PadLayout::stripLeft() + PadLayout::stripRight()) {
            QVERIFY(!column.contains(nullptr));
        }
    }

    // What was typed

    void findsTheLastWordThatIsFinished()
    {
        write("Teh");
        QCOMPARE(lastWord(), QByteArray());
        write(" ");
        QCOMPARE(lastWord(), QByteArray("Teh"));
        write("quick");
        QCOMPARE(lastWord(), QByteArray("Teh"));
        write(", ");
        QCOMPARE(lastWord(), QByteArray("quick"));
        QCOMPARE(m_Typed->finishedWords().first().start, 4);
        QCOMPARE(m_Typed->finishedWords().first().end, 9);
    }

    void findsOlderWordsBetweenOtherThings()
    {
        write("one (two), a.b three 4 fo");
        QList<QByteArray> found;
        const auto words = m_Typed->finishedWords();
        for (const auto& word : words) {
            QCOMPARE(m_Typed->from(word.start).left(word.end - word.start), word.text);
            found << word.text;
        }
        QCOMPARE(found, QList<QByteArray>({ "three", "two", "one" }));
        QVERIFY(!m_Typed->isLast(words.first()));
    }

    void backspaceReopensTheWord()
    {
        write("one twp ");
        type("Bksp");
        type("Bksp");
        QCOMPARE(lastWord(), QByteArray("one"));
        write("o ");
        QCOMPARE(lastWord(), QByteArray("two"));
    }

    void leavesAddressesFilesAndCodeAlone()
    {
        for (const char* text : { "exmaple.com ", "exmaple.com", "me@exmaple ", "home/usre ", "my-fiel ",
                                  "some_vlaue ", "x=teh ", "v2 ", "teh2 " }) {
            m_Typed->reset(true);
            write(text);
            // What remains may only be a word that stands on its own
            QVERIFY2(lastWord().isEmpty(), text);
        }
    }

    void forgetsWhenTheCursorMoves()
    {
        for (const char* key : { "Left", "Up", "Home", "Enter", "Tab", "Esc", "Del", "F5", "Win", "Alt" }) {
            write("teh ");
            type(key);
            QVERIFY2(lastWord().isEmpty(), key);
        }
        write("teh ");
        type("Shift");
        QCOMPARE(lastWord(), QByteArray("teh"));
        m_Typed->onKey(PadKey::get("v"), false, true);
        QCOMPARE(lastWord(), QByteArray());
    }

    void aFragmentAfterMovingIntoAWordIsNoWord()
    {
        write("a");
        type("Left");
        write("teh ");
        QCOMPARE(lastWord(), QByteArray());
        type("Enter");
        write("teh ");
        QCOMPARE(lastWord(), QByteArray("teh"));
        type("Enter");
        type("Bksp");
        write("ing ");
        QCOMPARE(lastWord(), QByteArray());
    }

    // Corrections

    void findsTheMeantWordFirst()
    {
        for (const char* typo : { "teh the", "Teh The", "adn and", "thsi this", "tyoe type", "wrold world",
                "recieve receive", "becuase because", "keybaord keyboard", "woudl would", "tomorow tomorrow",
                "jist just", "gor for", "yhe the", "tgat that", "wuth with", "fron from", "abiut about",
                "peopel people", "dispaly display", "becausr because", "reallt really", "dont don't", "cant can't",
                "ive I've", "didnt didn't", "thats that's" }) {
            const auto pair = QByteArray(typo).split(' ');
            const auto suggestions = m_Fixer->suggest(pair[0], 3);
            QVERIFY2(!suggestions.isEmpty(), typo);
            QCOMPARE(suggestions.first(), pair[1]);
        }
    }

    void leavesOtherWordsAlone()
    {
        for (const char* word : { "the", "hinge", "dog's", "USB", "iPhone", "ot", "kubectl", "ggg",
                                  "wwww", "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" }) {
            QVERIFY2(m_Fixer->suggest(word, 3).isEmpty(), word);
        }
    }

    void suggestsNoMoreThanAsked()
    {
        QVERIFY(m_Fixer->suggest("helo", 3).size() > 1);
        QCOMPARE(m_Fixer->suggest("helo", 1).size(), 1);
    }

    // Types into a text of its own, like a program would, and picks the first suggestion
    void aSuggestionReplacesTheWord_data()
    {
        QTest::addColumn<int>("known");
        QTest::addColumn<QString>("typed");
        QTest::addColumn<QString>("label");
        QTest::addColumn<QString>("fixed");
        QTest::newRow("last word") << 1 << "I saw teh " << "the" << "I saw the ";
        QTest::newRow("the program doesn't tell") << 0 << "I saw teh " << "the" << "I saw the ";
        QTest::newRow("older word") << 1 << "teh big one " << QString("teh %1 the").arg(QChar(0x2192)) << "the big one ";
        QTest::newRow("other text") << 2 << "I saw teh " << "the" << "I saw teh ";
    }

    void aSuggestionReplacesTheWord()
    {
        QFETCH(int, known);
        QFETCH(QString, typed);
        QFETCH(QString, label);
        QFETCH(QString, fixed);
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, WORDS);
        corrections.setTextCheck([&](const QByteArray& text) {
            using Result = Corrections::CheckResult;
            return known == 0 ? Result::Unknown
                 : known == 1 && editor.text.left(editor.cursor).endsWith(text) ? Result::Same : Result::Different;
        });
        for (QChar c : typed) {
            if (c.isUpper()) {
                keyboard.press(PadKey::get("Shift"));
                keyboard.release(PadKey::get("Shift"));
            }
            const PadKey* key = PadKey::get(c == ' ' ? QString("Space") : QString(c.toLower()));
            keyboard.press(key);
            corrections.keyPressed(key);
            keyboard.release(key);
        }
        QCOMPARE(QString(editor.text), typed);
        QTRY_VERIFY_WITH_TIMEOUT(corrections.labels().contains(label), 5000);
        corrections.choose(label);
        QTest::qWait(500);
        QCOMPARE(QString(editor.text), fixed);
        QCOMPARE(editor.cursor, editor.text.size());
        QCOMPARE(corrections.wasRefused(), known == 2);
    }

    // Trackpad

    void tapClicks()
    {
        Trackpad pad(&m_Output);
        pad.fingerDown(7, QPoint(100, 100), 0);
        pad.fingerUp(7, 60);
        QTRY_COMPARE_WITH_TIMEOUT(m_Output.sent, QStringList({ "+button0", "-button0" }), 1000);
        QCOMPARE(m_Output.moved, QPoint());
    }

    void tapWithTwoFingersClicksRight()
    {
        Trackpad pad(&m_Output);
        pad.fingerDown(1, QPoint(100, 100), 0);
        pad.fingerDown(2, QPoint(300, 100), 10);
        pad.fingerUp(1, 60);
        pad.fingerUp(2, 70);
        QTRY_COMPARE_WITH_TIMEOUT(m_Output.sent, QStringList({ "+button2", "-button2" }), 1000);
    }

    void aFingerMovesTheMouse()
    {
        Trackpad pad(&m_Output);
        pad.fingerDown(1, QPoint(100, 100), 0);
        for (int i = 1; i <= 20; i++) {
            pad.fingerMoved(1, QPoint(100 + 10 * i, 100), 16 * i);
        }
        QVERIFY(m_Output.moved.x() > 50);
        QCOMPARE(m_Output.moved.y(), 0);
        QCOMPARE(m_Output.sent, QStringList());
        pad.cancel();
    }

    void twoFingersScroll()
    {
        Trackpad pad(&m_Output);
        pad.fingerDown(1, QPoint(100, 500), 0);
        pad.fingerDown(2, QPoint(300, 500), 5);
        for (int i = 1; i <= 20; i++) {
            pad.fingerMoved(1, QPoint(100, 500 - 10 * i), 16 * i);
            pad.fingerMoved(2, QPoint(300, 500 - 10 * i), 16 * i);
        }
        // The page follows the fingers, so it goes on when they go up
        QVERIFY(m_Output.scrolled < 0);
        QCOMPARE(m_Output.moved, QPoint());
        QCOMPARE(m_Output.sent, QStringList());
        pad.cancel();
    }
};

QTEST_MAIN(TestPad)
#include "test.moc"
