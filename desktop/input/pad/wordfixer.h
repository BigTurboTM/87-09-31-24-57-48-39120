#pragma once

#include <QByteArray>
#include <QHash>
#include <QList>

#include <optional>

class LearnedWords;
class QIODevice;
class WordPredictor;

// Finds what someone probably meant to type on a touch keyboard. Mistakes that thumbs make, such as
// hitting the key next to the right one or swapping two letters, count less than others.
class WordFixer
{
public:
    // One word in lower case per line, the most common first
    explicit WordFixer(QIODevice* words);

    // Call it before suggest. Takes someone's own words, and what is likely after other words. Both have to
    // live longer.
    void setContext(const LearnedWords* learned, const WordPredictor* predictor);

    // Whether the dictionary has this word, in lower case
    bool isInDictionary(const QByteArray& word) const { return m_Ranks.contains(word); }

    // Whether it is a word, in lower case, that this or its user knows
    bool isKnown(const QByteArray& word) const;

    // Takes the words before it in this sentence, oldest first, or nothing if they aren't known, and
    // letters and apostrophes. Returns the most likely words first, or nothing if the word is fine or too
    // unusual to guess.
    QList<QByteArray> suggest(const std::optional<QList<QByteArray>>& before, const QByteArray& typed, int limit) const;

    // Whether the right letters were typed and only an apostrophe is missing
    static bool isOnlyApostrophe(const QByteArray& typed, const QByteArray& fix);

    // The cost of the mistakes that turn the meant word into the typed one, or more than max
    static float mistakes(const QByteArray& typed, const QByteArray& meant, float max);

private:
    static constexpr int k_MaxLength = 20;

    // The word with the apostrophe that it lacks, or nothing
    QByteArray withApostrophe(const QByteArray& word) const;

    // Words by their position in the list, the most common first
    QHash<QByteArray, int> m_Ranks;
    QList<QByteArray> m_ByLength[k_MaxLength + 1];

    const LearnedWords* m_Learned = nullptr;
    const WordPredictor* m_Predictor = nullptr;
};
