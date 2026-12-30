#pragma once

#include <QByteArray>
#include <QHash>
#include <QList>

#include <vector>

// How often words follow one or two others in English, from word-model-en.bin. Words are known by their
// number here, the most common first.
//
// The file has these parts, with little-endian numbers:
// - "WM1\n"
// - how many words, pairs and threes there are, 4 bytes each
// - the words, each with a line break after it, where number 0 is "^", the start of a sentence
// - how common each word is, a byte each
// - how many words follow each word, and then each pair, in that order, a varint each
// - the followers of each word, by number, and then those of each pair, 2 bytes each
// - how often they follow, a byte each
// A count c is stored as round(12 * log2(c)), up to 255. A pair is known by its place among the pairs.
class WordModel
{
public:
    // Stands for what is before the first word of a sentence
    static constexpr int k_Start = 0;
    static constexpr int k_Unknown = -1;

    explicit WordModel(const QByteArray& data);

    bool isValid() const { return !m_Words.isEmpty(); }
    int size() const { return m_Words.size(); }
    int find(const QByteArray& word) const { return m_Numbers.value(word, k_Unknown); }
    const QByteArray& word(int number) const { return m_Words.at(number); }

    // The group of words that follow this one or these two, or k_Unknown
    int groupAfter(int word) const { return word; }
    int groupAfter(int first, int second) const;
    int groupStart(int group) const { return group == k_Unknown ? 0 : m_Starts[group]; }
    int groupEnd(int group) const { return group == k_Unknown ? 0 : m_Starts[group + 1]; }
    int follower(int at) const { return m_Followers[at]; }

    // How likely a word is anywhere
    double share(int word) const;
    // How likely a word is in a group, as far as the group is big enough to say (Witten and Bell).
    // Takes how likely it is without looking at the group.
    double share(int group, int word, double otherwise) const;

    // The place of the first word in alphabetical order that is not before this text
    int placeOf(const QByteArray& text) const;
    int atPlace(int place) const { return m_Alphabet[place]; }
    // How likely the words from one place in alphabetical order to before another are anywhere, together
    double shareOfPlaces(int from, int to) const;
    // The same in a group
    double shareOfPlaces(int group, int from, int to, double otherwise) const;

private:
    int findIn(int group, int word) const;

    QList<QByteArray> m_Words;
    QHash<QByteArray, int> m_Numbers;
    std::vector<float> m_Counts;
    double m_Total = 0;
    // The numbers of the words in alphabetical order
    std::vector<int> m_Alphabet;
    // The place of each word there
    std::vector<int> m_Places;
    // How common the words before each place there are, together
    std::vector<double> m_Sums;

    // The words that follow the word n are those from m_Starts[n] to m_Starts[n + 1], by number. Every
    // such pair is a group itself, for the words that follow both.
    std::vector<int> m_Starts;
    std::vector<float> m_Totals;
    std::vector<quint16> m_Followers;
    std::vector<quint8> m_FollowerCounts;
};
