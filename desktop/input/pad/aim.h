#pragma once

#include <QByteArray>
#include <QHash>
#include <QJsonObject>
#include <QList>
#include <QPointF>
#include <QRectF>

#include <functional>
#include <vector>

// Decides which letter a touch near the edge of a key is for. It learns where the thumbs land when they
// want a letter, and asks which letters are likely next. The middle of a key is always for that key.
//
// It only keeps averages by letter, not what was typed. Sizes are in units, a hundredth of the narrow side
// of the screen.
class Aim
{
public:
    // Says how likely these lower case letters are next, as shares of 1, or nothing if anything can come next
    using Language = std::function<std::vector<double>(const QByteArray& letters)>;

    struct Tap
    {
        char letter;
        // Away from the middle of the letters around it, which may be the ones that were meant
        QHash<char, QPointF> away;
    };

    // The touches of one word
    struct Taps
    {
        QList<Tap> taps;

        // The letters they typed, in lower case
        QByteArray letters() const;
    };

    void setLanguage(const Language& language) { m_Language = language; }
    // Where the letters are
    void place(const QHash<char, QRectF>& letters) { m_Places = letters; }

    // The letter that a touch at this place is probably for. The nearest one is under the finger, or next to it.
    char choose(char nearest, QPointF at) const;

    // A touch at this place typed this letter
    void typed(char letter, QPointF at);
    // The last letter was deleted
    void deleted();
    // The touches since the last call
    Taps takeWord();

    // Learns from touches that were meant for the letters of this word, or for its first ones
    void learn(const Taps& taps, const QByteArray& meant);
    void forget();

    QJsonObject toJson() const;
    // Returns false and changes nothing if this isn't what toJson wrote
    bool read(const QJsonObject& json);

private:
    // Where the thumbs land on a letter, away from its middle
    struct Landing
    {
        double count = 0, x = 0, y = 0;

        QPointF mean() const;
    };

    QHash<char, QRectF> m_Places;
    QHash<char, Landing> m_Landings;
    Language m_Language;
    Taps m_Word;
};
