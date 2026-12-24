#pragma once

#include <QByteArray>
#include <QHash>
#include <QList>

class QIODevice;

// Finds what someone probably meant to type on a touch keyboard. Mistakes that thumbs make, such as
// hitting the key next to the right one or swapping two letters, count less than others.
class WordFixer
{
public:
    // One word in lower case per line, the most common first
    explicit WordFixer(QIODevice* words);

    // Takes letters and apostrophes. Returns the most likely words first, or nothing if the word
    // is fine or too unusual to guess.
    QList<QByteArray> suggest(const QByteArray& typed, int limit) const;

    // The cost of the mistakes that turn the meant word into the typed one, or more than max
    static float mistakes(const QByteArray& typed, const QByteArray& meant, float max);

private:
    static constexpr int k_MaxLength = 20;

    bool isKnown(const QByteArray& word) const;

    // Words by their position in the list, the most common first
    QHash<QByteArray, int> m_Ranks;
    QList<QByteArray> m_ByLength[k_MaxLength + 1];
};
