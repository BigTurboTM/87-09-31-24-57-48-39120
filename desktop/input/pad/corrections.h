#pragma once

#include "aim.h"
#include "textlearner.h"
#include "typedtext.h"
#include "typingmemory.h"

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

// Suggests words while they are typed, and fixes for those that were. Nothing changes until one is
// chosen, with one exception: a missing apostrophe is put in by itself, if the program has the word in
// front of the cursor. Programs such as terminals don't tell, and some put it in on their own.
//
// The last word is fixed by going back with Backspace and typing the rest again. To fix an older
// word, the cursor goes there and comes back. A program may have changed the text in the meantime,
// so older words are only offered, and only changed, when it says that the same text is in front
// of the cursor as was typed here.
class Corrections : public QObject
{
    Q_OBJECT

public:
    static constexpr int k_MaxOffers = 3;

    enum class CheckResult { Same, Different, Unknown };

    // Asks the program whether a text is the one right before the cursor
    using TextCheck = std::function<CheckResult(const QByteArray&)>;

    // The memory has to live longer. Where the thumbs land is learned for each keyboard by its name.
    Corrections(PadKeyboard* keyboard, TypingMemory* memory, const QString& name = "main", QObject* parent = nullptr);
    ~Corrections() override;

    // Without one, or if a program doesn't tell, only the last word can be fixed, and only by hand
    void setTextCheck(const TextCheck& check);

    void setEnabled(bool enabled);

    Aim& aim() { return m_Aim; }
    // A touch at this place types this letter. Call it before the key is sent.
    void touched(char letter, QPointF at);

    // Call it before a key is sent, and keyPressed once it was. Programs repeat a key that is held by
    // themselves.
    void beforeKey(const PadKey* key);
    void keyPressed(const PadKey* key);
    void keyHeld(const PadKey* key);

    // Forgets the text, because the cursor may be somewhere else
    void forget();

    // A way back after a fix, fixes for the last word and older ones, and then words to go on with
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
        // The word is at the cursor, and may have nothing typed of it yet
        bool completes = false;

        bool isSame(const Offer& other) const
        {
            return generation == other.generation && word.start == other.word.start && word.text == other.word.text;
        }
    };

    static Offer makeOffer(const TypedText::Word& word, const QByteArray& fix, bool last, int generation);
    void update();
    std::vector<double> chancesOf(const QByteArray& letters) const;
    void finishTaps(const QByteArray& word);
    void learnTaps(const Aim::Taps& taps, const QByteArray& meant);
    void forgetTaps();
    QList<QByteArray> fixesFor(const TypedText::Word& word);
    void checkOlderWords(bool again);
    void planCheckForLearning();
    void checkForLearning();
    // Asks whether everything that was typed from here on is in front of the cursor
    CheckResult check(int start);
    void checkAndReplace(bool again);
    void addWords(const TypedText::Word& typing, QList<Offer>& found);
    void startApostrophe(const TypedText::Word& word);
    bool needsApostrophe(const Offer& offer) const;
    void checkApostrophe(const Offer& offer, int count);
    void putApostrophe(const Offer& offer);
    void replace(const Offer& offer);
    void showRefusal(bool show);
    void press(const PadKey* key, int times);
    void type(const QByteArray& text);

    PadKeyboard* m_Keyboard;
    TypedText m_Typed;
    TypingMemory* m_Memory;
    const QString m_Name;
    Aim m_Aim;
    // The touches of the last word, if it is none and a fix has to tell what they were for
    Aim::Taps m_UnclearTaps;
    QByteArray m_UnclearWord;
    TextLearner m_Learner;
    TextCheck m_TextCheck;
    bool m_Enabled = true;

    QList<Offer> m_Offers;
    // Fixes by the last two words before a word and the word itself, empty while they are being looked up
    QHash<QByteArray, QList<QByteArray>> m_Fixes;
    // Words to leave the way they are
    QSet<QByteArray> m_Accepted;

    // The program has confirmed the text from here on, if it is still the same generation
    int m_ConfirmedFrom = INT_MAX;
    int m_Generation = 0;
    int m_LearningChecksFailed = 0;

    // What was chosen last, to change it back until the next word is finished
    std::unique_ptr<Offer> m_Undo;
    int m_WordsAtUndo = 0, m_MoreWordsToUndo = 0;

    // The word that got an apostrophe last, or was left without one because the program didn't confirm it
    std::unique_ptr<Offer> m_Apostrophe;
    bool m_ApostropheFailed = false;
    // The space at the end came with a word that was chosen
    bool m_AddedSpace = false;

    // What was chosen and waits for the program's answer
    std::unique_ptr<Offer> m_Waiting;
    bool m_Refused = false;

    QTimer m_CheckTimer, m_LearnTimer, m_RefusalTimer, m_ForgetTimer;

    QThreadPool m_Worker;
};
