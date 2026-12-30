#pragma once

#include <QByteArray>
#include <QList>

#include <optional>
#include <vector>

class LearnedWords;
class WordModel;

// Guesses the word that is being typed, or the next one, from the two before it: how often they follow
// each other in English, and how often someone has typed them that way
class WordPredictor
{
public:
    using Words = QList<QByteArray>;

    // Both have to live longer
    WordPredictor(const WordModel* model, const LearnedWords* learned);

    // Takes the words before it in this sentence, oldest first, or nothing if they aren't known, and
    // the letters of the word so far, which are empty for the next word. Returns the likeliest first.
    Words predict(const std::optional<Words>& before, const QByteArray& start, int limit) const;

    // How likely words are after these ones, as natural logarithms
    std::vector<double> chances(const std::optional<Words>& before, const Words& words) const;

    // How likely each of these letters comes next in a word that starts like this, as shares of 1, or
    // nothing if no word does. Quick enough for every touch.
    std::vector<double> nextLetters(const std::optional<Words>& before, const QByteArray& start, const QByteArray& letters) const;

private:
    class Place;

    const WordModel* m_Model;
    const LearnedWords* m_Learned;
};
