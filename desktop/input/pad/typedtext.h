#pragma once

#include <QByteArray>
#include <QList>

#include <functional>
#include <optional>

struct PadKey;

// What was typed since the cursor was last moved. Not every program says what is in its text
// box, so it is forgotten as soon as something else may have changed the text. The keyboard only types ASCII.
class TypedText
{
public:
    // A finished word, by where it starts and ends in the text
    struct Word
    {
        QByteArray text;
        int start, end;
    };

    // Called before text from the start on is forgotten, with its length. The other one is whether nothing
    // can be added to the word at the end anymore, because of Enter or Tab.
    using OnForget = std::function<void(int length, bool finished)>;
    void setOnForget(const OnForget& onForget) { m_OnForget = onForget; }

    // Call it for every key that was pressed, with the modifiers that were down
    void onKey(const PadKey* key, bool shift, bool otherModifier);

    void append(char c);
    void reset(bool startsWord, bool finished = false);

    // Changes whenever positions in the text no longer mean the same
    int generation() const { return m_Generation; }

    // Puts something else in place of a word
    void replace(const Word& word, const QByteArray& replacement);
    bool contains(const Word& word) const;

    int length() const { return m_Text.size(); }
    // What was typed from here on
    QByteArray from(int start) const { return m_Text.mid(start); }

    // The words that have something after them, the newest first. Addresses, file names and the
    // like are not words.
    QList<Word> finishedWords() const;

    // Every word, the oldest first, with the one at the cursor
    QList<Word> allWords() const;
    // Where the part without spaces starts that has this place in it or ends there
    int startOfPart(int at) const;

    // The word that is being typed, empty if the next key starts one, or nothing if this is something else
    std::optional<Word> wordAtCursor() const;
    // The words of the same sentence before this one, oldest first, or nothing if the one right before
    // it isn't known
    std::optional<QList<QByteArray>> sentenceBefore(const Word& word) const;
    bool endsWithSpace() const { return m_Text.endsWith(' '); }

    // Whether nothing but spaces, punctuation and an unfinished word comes after the word
    bool isLast(const Word& word) const;

private:
    bool wordBetween(int start, int end, Word* word) const;

    QByteArray m_Text;
    // False if there may be letters right before the text, so that its first word is only a part of one
    bool m_StartsWord = true;
    int m_Generation = 0;
    OnForget m_OnForget;
};
