#pragma once

#include "typedtext.h"

#include <QHash>
#include <QObject>
#include <QSet>
#include <QStringList>
#include <QThreadPool>
#include <QTimer>

#include <climits>
#include <functional>
#include <memory>

class PadKeyboard;
class WordFixer;

// Suggests fixes for words that were typed. Nothing changes until one is chosen.
//
// The last word is fixed by going back with Backspace and typing the rest again. To fix an older
// word, the cursor goes there and comes back. A program may have changed the text in the meantime,
// so older words are only offered, and only changed, when it says that the same text is in front
// of the cursor as was typed here.
class Corrections : public QObject
{
    Q_OBJECT

public:
    enum class CheckResult { Same, Different, Unknown };

    // Asks the program whether a text is the one right before the cursor
    using TextCheck = std::function<CheckResult(const QByteArray&)>;

    // The words are a file with one per line, see WordFixer
    Corrections(PadKeyboard* keyboard, const QString& words, QObject* parent = nullptr);
    ~Corrections() override;

    // Without one, or if a program doesn't tell, only the last word can be fixed
    void setTextCheck(const TextCheck& check);

    void setEnabled(bool enabled);

    // Call it for each key after it was sent. Programs repeat a key that is held by themselves.
    void keyPressed(const PadKey* key);
    void keyHeld(const PadKey* key);

    // Forgets the text, because the cursor may be somewhere else
    void forget();

    // Fixes for the last word, or a way back after choosing one, and then fixes for older words
    QStringList labels() const;
    // The fix that is being made, or empty
    QString waitingLabel() const;
    // True for a moment after a fix couldn't be made because the program has other text
    bool wasRefused() const { return m_Refused; }

    void choose(const QString& label);
    // Leaves the word as it is and doesn't suggest anything for it again
    void dismiss(const QString& label);

signals:
    void changed();

private:
    struct Offer
    {
        QString label;
        TypedText::Word word;
        QByteArray fix;
        bool last;
        // The word's place only means something as long as this is the text's generation
        int generation;
    };

    static Offer makeOffer(const TypedText::Word& word, const QByteArray& fix, bool last, int generation);
    void update();
    QList<QByteArray> fixesFor(const QByteArray& word);
    void checkOlderWords(bool again);
    CheckResult check(const QByteArray& text) const;
    void checkAndReplace(bool again);
    void replace(const Offer& offer);
    void showRefusal(bool show);
    void press(const PadKey* key, int times);
    void type(const QByteArray& text);

    PadKeyboard* m_Keyboard;
    TypedText m_Typed;
    TextCheck m_TextCheck;
    bool m_Enabled = true;

    QList<Offer> m_Offers;
    // Fixes by word, empty while they are being looked up
    QHash<QByteArray, QList<QByteArray>> m_Fixes;
    // Words to leave the way they are
    QSet<QByteArray> m_Accepted;

    // The program has confirmed the text from here on, if it is still the same generation
    int m_ConfirmedFrom = INT_MAX;
    int m_Generation = 0;

    // What was chosen last, to change it back until the next word is finished
    std::unique_ptr<Offer> m_Undo;
    int m_WordsAtUndo = 0;

    // What was chosen and waits for the program's answer
    std::unique_ptr<Offer> m_Waiting;
    bool m_Refused = false;

    QTimer m_CheckTimer, m_RefusalTimer, m_ForgetTimer;

    // Only used on the worker thread
    std::unique_ptr<WordFixer> m_Words;
    QThreadPool m_Worker;
};
