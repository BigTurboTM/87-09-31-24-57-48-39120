#pragma once

#include <QByteArray>
#include <QList>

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

    // Call it for every key that was pressed, with the modifiers that were down
    void onKey(const PadKey* key, bool shift, bool otherModifier);

    void append(char c);
    void reset(bool startsWord);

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

    // Whether nothing but spaces, punctuation and an unfinished word comes after the word
    bool isLast(const Word& word) const;

private:
    bool wordBetween(int start, int end, Word* word) const;

    QByteArray m_Text;
    // False if there may be letters right before the text, so that its first word is only a part of one
    bool m_StartsWord = true;
    int m_Generation = 0;
};
