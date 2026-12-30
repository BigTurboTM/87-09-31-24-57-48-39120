#include "aim.h"
#include "corrections.h"
#include "padkeyboard.h"
#include "reflection.h"
#include "textlearner.h"
#include "trackpad.h"
#include "typedtext.h"
#include "typingmemory.h"
#include "wordfixer.h"
#include "wordpredictor.h"

#include <QFile>
#include <QJsonArray>
#include <QJsonObject>
#include <QTemporaryDir>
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
            const char c = vk == 0xDE ? '\'' : vk == 0xBE ? '.' : vk;
            text.insert(cursor++, c >= 'A' && c <= 'Z' && !shift ? c - 'A' + 'a' : c);
        }
    }

    QByteArray text;
    int cursor = 0;
    bool shift = false;
};

// The letters of a phone's keyboard, in units
class Thumbs
{
public:
    Thumbs()
    {
        const QByteArray rows[] { "qwertyuiop", "asdfghjkl", "zxcvbnm" };
        const qreal starts[] { 0, .5, 1.5 };
        for (int row = 0; row < 3; row++) {
            for (int i = 0; i < rows[row].size(); i++) {
                places.insert(rows[row].at(i), QRectF(1.8 + (i + starts[row]) * 9.74, row * 14.36, 8.74, 13.36));
            }
        }
        aim.place(places);
    }

    // What a touch this far from the middle of a letter types
    char touch(char near, qreal x, qreal y) const { return aim.choose(near, places[near].center() + QPointF(x, y)); }
    Aim::Taps type(const QByteArray& word, qreal x, qreal y)
    {
        for (char c : word) {
            aim.typed(c, places[c].center() + QPointF(x, y));
        }
        return aim.takeWord();
    }
    void learn(int times, const QByteArray& word, qreal x, qreal y)
    {
        for (int i = 0; i < times; i++) {
            aim.learn(type(word, x, y), word);
        }
    }
    // Only this letter can come next
    void expect(char expected)
    {
        aim.setLanguage([expected](const QByteArray& letters) {
            std::vector<double> chances;
            for (char c : letters) {
                chances.push_back(c == expected ? 1 : 0);
            }
            return chances;
        });
    }

    QHash<char, QRectF> places;
    Aim aim;
};

class LearnedList : public TextLearner::Memory
{
public:
    void learn(const std::optional<QList<QByteArray>>& before, const QByteArray& word) override
    {
        words << (before ? before->join(' ') : QByteArray("?")) + '|' + word;
    }

    QList<QByteArray> words;
};

}

class TestPad : public QObject
{
    Q_OBJECT

private:
    Recorder m_Output;
    std::unique_ptr<PadKeyboard> m_Keyboard;
    std::unique_ptr<TypedText> m_Typed;
    std::unique_ptr<QTemporaryDir> m_Folder;
    std::unique_ptr<TypingMemory> m_Memory;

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

    std::unique_ptr<TypingMemory> makeMemory() const
    {
        auto memory = std::make_unique<TypingMemory>(WORDS "/words-en.txt", WORDS "/word-model-en.bin", m_Folder->filePath("learned"));
        memory->load();
        return memory;
    }
    static void learn(TypingMemory& memory, const QByteArray& sentence)
    {
        const QList<QByteArray> words = sentence.split(' ');
        for (int i = 0; i < words.size(); i++) {
            memory.learn(words.first(i), words.at(i));
        }
    }
    static QList<QByteArray> predict(const TypingMemory& memory, const QByteArray& before, const QByteArray& start = {})
    {
        return memory.predictor()->predict(before.split(' '), start, 3);
    }

    // Like a program with a text box, which may tell what is in it
    void typeInto(PadKeyboard& keyboard, Corrections& corrections, const QString& text)
    {
        for (QChar c : text) {
            if (c.isUpper()) {
                keyboard.press(PadKey::get("Shift"));
                keyboard.release(PadKey::get("Shift"));
            }
            const PadKey* key = PadKey::get(c == ' ' ? QString("Space") : QString(c.toLower()));
            corrections.beforeKey(key);
            keyboard.press(key);
            corrections.keyPressed(key);
            keyboard.release(key);
        }
    }
    static Corrections::TextCheck checkOf(const Editor& editor)
    {
        return [&editor](const QByteArray& text) {
            using Result = Corrections::CheckResult;
            return editor.text.left(editor.cursor).endsWith(text) ? Result::Same : Result::Different;
        };
    }

private slots:
    void init()
    {
        m_Folder = std::make_unique<QTemporaryDir>();
        m_Memory = makeMemory();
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
            for (const auto& cell : *PadLayout::firstRow(symbols, false)) {
                QVERIFY(cell.key != nullptr);
                keys++;
            }
            for (const auto& row : PadLayout::rows(symbols)) {
                for (const auto& cell : row) {
                    QVERIFY(cell.weight > 0);
                    keys += cell.key != nullptr;
                }
            }
            QVERIFY(keys > 30);
        }
        for (const auto& row : PadLayout::digits()) {
            QCOMPARE(row.size(), 3);
            for (const auto& cell : row) {
                QVERIFY(cell.key != nullptr);
            }
        }
        for (const auto& column : PadLayout::stripLeft() + PadLayout::stripRight()) {
            QVERIFY(!column.contains(nullptr));
        }
    }

    void everyLetterHasItsOwnSymbol()
    {
        QSet<const PadKey*> symbols;
        for (char c : QByteArray("qwertyuiopasdfghjklzxcvbnm,.")) {
            const PadKey* symbol = PadKey::get(QString(QLatin1Char(c)))->swiped;
            QVERIFY(symbol != nullptr);
            symbols.insert(symbol);
        }
        QCOMPARE(symbols.size(), 28);
        QCOMPARE(PadKey::get("q")->swiped, PadKey::get("1"));
        QCOMPARE(PadKey::get("a")->swiped, PadKey::get("@"));
        QCOMPARE(PadKey::get("Enter")->swiped, nullptr);
    }

    void shiftForASymbolIsNotShown()
    {
        press("@");
        QVERIFY(!m_Keyboard->isShiftActive());
        QVERIFY(!m_Keyboard->isIdle());
        release("@");
        QVERIFY(m_Keyboard->isIdle());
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
            const auto suggestions = m_Memory->fixer()->suggest(std::nullopt, pair[0], 3);
            QVERIFY2(!suggestions.isEmpty(), typo);
            QCOMPARE(suggestions.first(), pair[1]);
        }
    }

    void leavesOtherWordsAlone()
    {
        for (const char* word : { "the", "hinge", "dog's", "USB", "iPhone", "ot", "kubectl", "ggg",
                                  "wwww", "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" }) {
            QVERIFY2(m_Memory->fixer()->suggest(std::nullopt, word, 3).isEmpty(), word);
        }
    }

    void suggestsNoMoreThanAsked()
    {
        QVERIFY(m_Memory->fixer()->suggest(std::nullopt, "helo", 3).size() > 1);
        QCOMPARE(m_Memory->fixer()->suggest(std::nullopt, "helo", 1).size(), 1);
    }

    void predictsWords()
    {
        const WordPredictor& predictor = *m_Memory->predictor();
        using Words = QList<QByteArray>;
        QCOMPARE(predictor.predict(Words { "Thank" }, "", 3).first(), QByteArray("you"));
        QCOMPARE(predictor.predict(Words { "very", "good" }, "l", 3).first(), QByteArray("luck"));
        QCOMPARE(predictor.predict(std::nullopt, "th", 3), Words({ "the", "that", "they" }));
        QCOMPARE(predictor.predict(std::nullopt, "xqz", 3), Words());
        QVERIFY(predictor.predict(Words(), "", 3).contains("I"));
        QCOMPARE(predictor.predict(Words(), "Th", 3).first(), QByteArray("The"));
        QCOMPARE(predictor.predict(std::nullopt, "mond", 3).first(), QByteArray("Monday"));
    }

    void theSentenceSaysWhatWasMeant()
    {
        const WordFixer& fixer = *m_Memory->fixer();
        QCOMPARE(fixer.suggest(QList<QByteArray> { "fill", "out", "the" }, "foem", 3).first(), QByteArray("form"));
        QCOMPARE(fixer.suggest(QList<QByteArray> { "looking" }, "gor", 3).first(), QByteArray("for"));
        QCOMPARE(fixer.suggest(QList<QByteArray> { "we" }, "gor", 3).first(), QByteArray("got"));
    }

    // Learning

    void ownPhrasesComeFirst()
    {
        QVERIFY(!predict(*m_Memory, "restart the").contains("Hudson"));
        for (int i = 0; i < 5; i++) {
            learn(*m_Memory, "please restart the Hudson server now");
        }
        QCOMPARE(predict(*m_Memory, "restart the").first(), QByteArray("Hudson"));
        QVERIFY(predict(*m_Memory, "the hudson").contains("server"));
        // English still counts
        QCOMPARE(predict(*m_Memory, "thank").first(), QByteArray("you"));
    }

    void ownWordsAreRightAndMeant()
    {
        for (int i = 0; i < 2; i++) {
            learn(*m_Memory, "restart kubectl");
        }
        QVERIFY(!m_Memory->fixer()->suggest(std::nullopt, "kubetcl", 3).contains("kubectl"));
        learn(*m_Memory, "restart kubectl");
        QCOMPARE(m_Memory->fixer()->suggest(std::nullopt, "kubetcl", 3).first(), QByteArray("kubectl"));
        m_Memory->accept("thsi");
        QCOMPARE(m_Memory->fixer()->suggest(std::nullopt, "thsi", 3), QList<QByteArray>());
    }

    void learnedWordsAreKeptInAFileOfTheUser()
    {
        for (int i = 0; i < 4; i++) {
            learn(*m_Memory, "restart kubectl");
        }
        learn(*m_Memory, "open swordfisch");
        m_Memory->saveChanges();
        QFile file(m_Folder->filePath("learned"));
        QVERIFY(file.open(QIODevice::ReadOnly));
        const QByteArray saved = file.readAll();
        QVERIFY(saved.contains("kubectl"));
        QVERIFY(!saved.contains("swordfisch"));
        QVERIFY(!(file.permissions() & (QFile::ReadGroup | QFile::ReadOther)));
        QCOMPARE(predict(*makeMemory(), "restart").first(), QByteArray("kubectl"));
    }

    void deletingTheFileForgetsTheWords()
    {
        for (int i = 0; i < 4; i++) {
            learn(*m_Memory, "restart kubectl");
        }
        m_Memory->saveChanges();
        QVERIFY(QFile::remove(m_Folder->filePath("learned")));
        learn(*m_Memory, "go home");
        m_Memory->saveChanges();
        QVERIFY(!predict(*m_Memory, "restart").contains("kubectl"));
        QVERIFY(!predict(*makeMemory(), "restart").contains("kubectl"));
    }

    void onlyWhatAProgramHasIsLearned()
    {
        LearnedList list;
        TextLearner learner(m_Typed.get(), &list);
        auto writeAndSee = [&](const QString& text, bool see) {
            write(text);
            learner.changed();
            if (see) {
                const int start = learner.unseenFrom();
                learner.seen(start, m_Typed->from(start));
            }
        };
        writeAndSee("hunter two ", false);
        type("Enter");
        QCOMPARE(list.words, QList<QByteArray>());

        writeAndSee("see you ", true);
        QCOMPARE(learner.unseenFrom(), -1);
        writeAndSee("soon", false);
        // Enter comes too quickly to ask about the last word
        type("Enter");
        QCOMPARE(list.words, QList<QByteArray>({ "|see", "see|you", "see you|soon" }));

        list.words.clear();
        writeAndSee("open the ", true);
        for (int i = 0; i < 4; i++) {
            type("Bksp");
            learner.changed();
        }
        writeAndSee("a box ", false);
        m_Typed->reset(true);
        QCOMPARE(list.words, QList<QByteArray>({ "|open" }));

        list.words.clear();
        for (int i = 0; i < 400; i++) {
            writeAndSee("home ", true);
        }
        m_Typed->reset(true);
        // Only the word right after each cut is lost
        QVERIFY(list.words.size() >= 395 && list.words.size() <= 400);
    }

    void aWordIsCompletedWithItsSpace_data()
    {
        QTest::addColumn<bool>("tells");
        QTest::newRow("the program tells its text") << true;
        QTest::newRow("it doesn't") << false;
    }

    void aWordIsCompletedWithItsSpace()
    {
        QFETCH(bool, tells);
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        if (tells) {
            corrections.setTextCheck(checkOf(editor));
        }
        QTRY_VERIFY(corrections.labels().contains("I"));
        typeInto(keyboard, corrections, "thank y");
        QCOMPARE(corrections.labels().first(), QString("you"));
        corrections.choose("you");
        QCOMPARE(editor.text, QByteArray("thank you "));
        corrections.choose("so");
        QCOMPARE(editor.text, QByteArray("thank you so "));
        typeInto(keyboard, corrections, ".");
        QCOMPARE(editor.text, QByteArray("thank you so."));
    }

    void aWordIsNotPutWhereTheCursorWentSince()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        corrections.setTextCheck(checkOf(editor));
        typeInto(keyboard, corrections, "thank ");
        editor.cursor = 2;
        QVERIFY(corrections.labels().contains("you"));
        corrections.choose("you");
        QTRY_VERIFY(corrections.wasRefused());
        QCOMPARE(editor.text, QByteArray("thank "));
    }

    // As in a terminal, which doesn't tell its text
    void theNextWordIsSuggestedBesideUndo()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        typeInto(keyboard, corrections, " teh ");
        const QString fix = QString("teh %1 the").arg(QChar(0x2192));
        QTRY_COMPARE(corrections.labels().value(0), fix);
        corrections.choose(fix);
        QCOMPARE(editor.text, QByteArray(" the "));
        typeInto(keyboard, corrections, "keyb");
        QCOMPARE(corrections.labels().mid(0, 2), QStringList({ "Undo the", "keyboard" }));
        corrections.choose("keyboard");
        QCOMPARE(editor.text, QByteArray(" the keyboard "));
    }

    void aMissingApostropheIsAddedAndCanBeUndone()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        corrections.setTextCheck(checkOf(editor));
        typeInto(keyboard, corrections, "i dont ");
        QTRY_COMPARE(editor.text, QByteArray("i don't "));
        QCOMPARE(corrections.labels().first(), QString("Undo don't"));
        typeInto(keyboard, corrections, "like it ");
        corrections.choose("Undo don't");
        QTRY_COMPARE(editor.text, QByteArray("i dont like it "));
        typeInto(keyboard, corrections, "dont ");
        QTest::qWait(600);
        QCOMPARE(editor.text, QByteArray("i dont like it dont "));

        // The word is typed again, which must not let go of what is under the fingers
        typeInto(keyboard, corrections, "cant ");
        keyboard.press(PadKey::get("Shift"));
        QTest::qWait(300);
        QCOMPARE(editor.text, QByteArray("i dont like it dont cant "));
        keyboard.release(PadKey::get("Shift"));
        typeInto(keyboard, corrections, "b");
        QTRY_COMPARE(editor.text, QByteArray("i dont like it dont can't B"));
    }

    void noApostropheByItselfIfTheProgramDoesNotTell()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        corrections.setTextCheck([](const QByteArray&) { return Corrections::CheckResult::Unknown; });
        typeInto(keyboard, corrections, "dont ");
        const QString fix = QString("dont ") + QChar(0x2192) + " don't";
        QTRY_VERIFY(corrections.labels().contains(fix));
        QCOMPARE(editor.text, QByteArray("dont "));
        corrections.choose(fix);
        QCOMPARE(editor.text, QByteArray("don't "));
    }

    void typedWordsAreLearned()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        corrections.setTextCheck(checkOf(editor));
        for (int i = 0; i < 4; i++) {
            typeInto(keyboard, corrections, "restart kubectl ");
            QTest::qWait(300);
            corrections.forget();
        }
        QCOMPARE(predict(*m_Memory, "restart").first(), QByteArray("kubectl"));
        // As in a password box
        corrections.setEnabled(false);
        for (int i = 0; i < 4; i++) {
            typeInto(keyboard, corrections, "restart wombatz ");
            QTest::qWait(300);
            corrections.forget();
        }
        QVERIFY(!predict(*m_Memory, "restart", "wom").contains("wombatz"));
    }

    void aProgramThatNeverHasTheTextIsNotAskedForever()
    {
        Corrections corrections(m_Keyboard.get(), m_Memory.get());
        int asked = 0;
        corrections.setTextCheck([&asked](const QByteArray&) {
            asked++;
            return Corrections::CheckResult::Different;
        });
        typeInto(*m_Keyboard, corrections, "please restart ");
        QTest::qWait(1500);
        QCOMPARE(asked, 5);
        typeInto(*m_Keyboard, corrections, "home ");
        QTest::qWait(500);
        QCOMPARE(asked, 5);
    }

    // Picks a fix
    void aSuggestionReplacesTheWord_data()
    {
        QTest::addColumn<int>("known");
        QTest::addColumn<QString>("typed");
        QTest::addColumn<QString>("label");
        QTest::addColumn<QString>("fixed");
        QTest::newRow("last word") << 1 << "I saw teh " << QString("teh %1 the").arg(QChar(0x2192)) << "I saw the ";
        QTest::newRow("the program doesn't tell") << 0 << "I saw teh " << QString("teh %1 the").arg(QChar(0x2192)) << "I saw the ";
        QTest::newRow("older word") << 1 << "teh big one " << QString("teh %1 the").arg(QChar(0x2192)) << "the big one ";
        QTest::newRow("other text") << 2 << "I saw teh " << QString("teh %1 the").arg(QChar(0x2192)) << "I saw teh ";
    }

    void aSuggestionReplacesTheWord()
    {
        QFETCH(int, known);
        QFETCH(QString, typed);
        QFETCH(QString, label);
        QFETCH(QString, fixed);
        Editor editor;
        PadKeyboard keyboard(&editor);
        Corrections corrections(&keyboard, m_Memory.get());
        corrections.setTextCheck([&](const QByteArray& text) {
            using Result = Corrections::CheckResult;
            return known == 0 ? Result::Unknown
                 : known == 1 && editor.text.left(editor.cursor).endsWith(text) ? Result::Same : Result::Different;
        });
        typeInto(keyboard, corrections, typed);
        QCOMPARE(QString(editor.text), typed);
        QTRY_VERIFY_WITH_TIMEOUT(corrections.labels().contains(label), 5000);
        corrections.choose(label);
        QTest::qWait(500);
        QCOMPARE(QString(editor.text), fixed);
        QCOMPARE(editor.cursor, editor.text.size());
        QCOMPARE(corrections.wasRefused(), known == 2);
    }

    // Taps between letters

    void theNearestLetterIsTypedAtFirst()
    {
        Thumbs thumbs;
        for (qreal x : { -4.3, 0., 4.3 }) {
            for (qreal y : { -6.2, 0., 6.2 }) {
                QCOMPARE(thumbs.touch('g', x, y), 'g');
            }
        }
        // Anything can come next
        thumbs.aim.setLanguage([](const QByteArray&) { return std::vector<double>(); });
        QCOMPARE(thumbs.touch('e', 4, 0), 'e');
    }

    void theLikelierLetterIsTypedBetweenTwo()
    {
        Thumbs thumbs;
        thumbs.expect('r');
        QCOMPARE(thumbs.touch('e', 4, 0), 'r');
        QCOMPARE(thumbs.touch('e', -4, 0), 'e');
        thumbs.expect('d');
        QCOMPARE(thumbs.touch('e', 3, 6.5), 'd');
    }

    void theMiddleOfAKeyIsOnlyForItsLetter()
    {
        Thumbs thumbs;
        thumbs.learn(300, "r", -8, 0);
        thumbs.expect('r');
        QCOMPARE(thumbs.touch('e', 2.1, 0), 'e');
        QCOMPARE(thumbs.touch('e', 2.1, 3.2), 'e');
    }

    void itLearnsWhereTheThumbsLand()
    {
        Thumbs thumbs;
        thumbs.learn(3, "e", 4, 0);
        QCOMPARE(thumbs.touch('r', -4.2, 0), 'r');
        // This thumb lands far to the right on E, and in the middle of R
        thumbs.learn(60, "e", 4, 0);
        thumbs.learn(60, "r", 0, 0);
        QCOMPARE(thumbs.touch('r', -4.2, 0), 'e');
        QCOMPARE(thumbs.touch('r', -2, 0), 'r');
        QCOMPARE(thumbs.touch('t', -4.2, 0), 't');

        Thumbs again;
        QVERIFY(again.aim.read(thumbs.aim.toJson()));
        QCOMPARE(again.touch('r', -4.2, 0), 'e');
        QVERIFY(!again.aim.read(QJsonObject { { "a", QJsonArray { 9 } } }));
        QCOMPARE(again.touch('r', -4.2, 0), 'e');
        again.aim.forget();
        QCOMPARE(again.touch('r', -4.2, 0), 'r');
    }

    void itOnlyLearnsFromTouchesWithAClearLetter()
    {
        Thumbs thumbs;
        for (int i = 0; i < 60; i++) {
            thumbs.aim.learn(thumbs.type("ee", 4, 0), "wee");
            thumbs.type("e", 4, 0);
            thumbs.aim.typed('e', thumbs.places['e'].center() + QPointF(4, 0));
            thumbs.aim.deleted();
            thumbs.aim.learn(thumbs.aim.takeWord(), "e");
        }
        QCOMPARE(thumbs.aim.toJson(), QJsonObject());
        // The thumb wanted E and landed on the edge of W
        for (int i = 0; i < 60; i++) {
            thumbs.aim.learn(thumbs.type("w", 4, 0), "e");
        }
        QCOMPARE(thumbs.touch('w', 4, 0), 'e');
    }

    void theNextLettersAddUpToTheWords()
    {
        m_Memory->load();
        for (int i = 0; i < 3; i++) {
            learn(*m_Memory, "see Zorblax now");
        }
        const WordPredictor* predictor = m_Memory->predictor();
        const QByteArray letters = "abcdefghijklmnopqrstuvwxyz'";
        const std::optional<QList<QByteArray>> befores[] { std::nullopt, QList<QByteArray>(), QList<QByteArray> { "in", "the" }, QList<QByteArray> { "see" } };
        for (const auto& before : befores) {
            double sum = 0;
            for (double chance : predictor->nextLetters(before, "", letters)) {
                sum += chance;
            }
            QVERIFY2(std::abs(sum - 1) < .01, QByteArray::number(sum));
        }
        const std::vector<double> afterT = predictor->nextLetters(std::nullopt, "t", "hj");
        QVERIFY(afterT[0] > .3 && afterT[1] < .001);
        QVERIFY(predictor->nextLetters(QList<QByteArray> { "see" }, "zo", "r")[0] > .5);
        QVERIFY(predictor->nextLetters(std::nullopt, "xqz", letters).empty());
    }

    // Each keyboard learns on its own
    void touchesOfWordsAndFixesAreLearned()
    {
        Editor editor;
        PadKeyboard keyboard(&editor);
        const Thumbs thumbs;
        {
            Corrections corrections(&keyboard, m_Memory.get(), "small");
            corrections.setTextCheck(checkOf(editor));
            corrections.aim().place(thumbs.places);
            const auto write = [&](const QByteArray& text, qreal x) {
                for (char c : text) {
                    if (c != ' ') {
                        corrections.touched(c, thumbs.places[c].center() + QPointF(x, 0));
                    }
                    typeInto(keyboard, corrections, QString(QLatin1Char(c)));
                }
            };
            const auto learned = [&]() { return m_Memory->landings("small").keys(); };
            write("we ", 1);
            QCOMPARE(learned(), QStringList({ "e", "w" }));
            // Nobody knows what this was for, until it is fixed
            write("tgis ", 1);
            QCOMPARE(learned(), QStringList({ "e", "w" }));
            const QString fix = QString("tgis ") + QChar(0x2192) + " this";
            QTRY_VERIFY(corrections.labels().contains(fix));
            corrections.choose(fix);
            QTRY_COMPARE(editor.text, QByteArray("we this "));
            QCOMPARE(learned(), QStringList({ "e", "h", "i", "s", "t", "w" }));
            // As in a password box
            corrections.setEnabled(false);
            write("dog ", 1);
            corrections.setEnabled(true);
            QCOMPARE(learned().size(), 6);
            // The cursor went elsewhere in the middle of a word
            write("do", 1);
            corrections.forget();
            write("g ", 1);
            write("a", 1);
            QCOMPARE(learned().size(), 6);
        }
        QCOMPARE(m_Memory->landings("main"), QJsonObject());
        m_Memory->saveChanges();
        QCOMPARE(makeMemory()->landings("small"), m_Memory->landings("small"));
        QVERIFY(!(QFile::permissions(m_Folder->filePath("thumbs.json")) & (QFile::ReadGroup | QFile::ReadOther)));
    }

    void keyboardsShareTheirWords()
    {
        const auto open = [this]() {
            return TypingMemory::shared(WORDS "/words-en.txt", WORDS "/word-model-en.bin", m_Folder->filePath("shared"));
        };
        const auto one = open();
        QCOMPARE(open(), one);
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

    void quickFlick_data()
    {
        QTest::addColumn<QList<QPoint>>("steps");
        QTest::addColumn<int>("stepMs");
        QTest::addColumn<bool>("clicks");
        // Places after landing, one per report of the panel
        QTest::newRow("short") << QList<QPoint> { { 6, 0 }, { 15, 1 }, { 24, 2 } } << 12 << false;
        QTest::newRow("tiny") << QList<QPoint> { { 7, 2 }, { 16, 4 } } << 12 << false;
        QTest::newRow("one report") << QList<QPoint> { { 0, 28 } } << 16 << false;
        QTest::newRow("diagonal") << QList<QPoint> { { 8, 8 }, { 18, 18 } } << 30 << false;
        QTest::newRow("slower") << QList<QPoint> { { 8, 0 }, { 16, 0 }, { 25, 0 } } << 40 << false;
        // Thumbs roll while they tap
        QTest::newRow("still") << QList<QPoint> {} << 16 << true;
        QTest::newRow("brief tap") << QList<QPoint> { { 5, 9 } } << 12 << true;
        QTest::newRow("rolling tap") << QList<QPoint> { { 4, 5 }, { 8, 11 }, { 9, 14 } } << 18 << true;
        QTest::newRow("wobbling tap") << QList<QPoint> { { 6, 0 }, { 0, 4 }, { 6, 2 } } << 25 << true;
    }

    void quickFlick()
    {
        QFETCH(QList<QPoint>, steps);
        QFETCH(int, stepMs);
        QFETCH(bool, clicks);
        Trackpad pad(&m_Output);
        qint64 time = 0;
        pad.fingerDown(1, QPoint(100, 100), time);
        for (QPoint step : steps) {
            pad.fingerMoved(1, QPoint(100, 100) + step, time += stepMs);
        }
        pad.fingerUp(1, time + stepMs);
        QTest::qWait(300);
        QCOMPARE(m_Output.sent, clicks ? QStringList({ "+button0", "-button0" }) : QStringList());
        QCOMPARE(m_Output.moved.isNull(), steps.isEmpty());
    }

    void quickFlickGoesOn()
    {
        Trackpad pad(&m_Output);
        pad.fingerDown(1, QPoint(100, 100), 0);
        pad.fingerMoved(1, QPoint(128, 100), 16);
        const int before = m_Output.moved.x();
        pad.fingerUp(1, 24);
        QTRY_VERIFY(m_Output.moved.x() > before + 20);
        QCOMPARE(m_Output.sent, QStringList());
    }

    void quickFlickWithTwoFingersClicksNothing_data()
    {
        QTest::addColumn<int>("firstUp");
        QTest::newRow("first lifts first") << 1;
        QTest::newRow("second lifts first") << 2;
    }

    void quickFlickWithTwoFingersClicksNothing()
    {
        QFETCH(int, firstUp);
        Trackpad pad(&m_Output);
        pad.fingerDown(1, QPoint(100, 100), 0);
        pad.fingerDown(2, QPoint(300, 100), 2);
        for (int i = 1; i <= 3; i++) {
            pad.fingerMoved(1, QPoint(100, 100 + 7 * i), 12 * i);
            pad.fingerMoved(2, QPoint(300, 100 + 7 * i), 12 * i);
        }
        pad.fingerUp(firstUp, 48);
        pad.fingerUp(3 - firstUp, 50);
        QTest::qWait(300);
        QCOMPARE(m_Output.sent, QStringList());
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
