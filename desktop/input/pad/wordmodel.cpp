#include "wordmodel.h"

#include <QtEndian>

#include <algorithm>
#include <array>
#include <cmath>

// A word that isn't in the model counts as this many uses, and the model as this many more
static constexpr double k_UnknownCount = 0.01, k_More = 1000;

static float count(quint8 stored)
{
    static const std::array<float, 256> s_Counts = []() {
        std::array<float, 256> counts;
        for (int i = 0; i < 256; i++) {
            counts[i] = std::pow(2.0f, i / 12.0f);
        }
        return counts;
    }();
    return s_Counts[stored];
}

// The file comes with this code, so it's either there or not, but never damaged
WordModel::WordModel(const QByteArray& data)
{
    if (!data.startsWith("WM1\n") || data.size() < 16) {
        return;
    }
    const char* at = data.constData() + 4;
    const int words = qFromLittleEndian<quint32>(at), pairs = qFromLittleEndian<quint32>(at + 4),
              threes = qFromLittleEndian<quint32>(at + 8);
    at += 12;

    m_Words.reserve(words);
    m_Numbers.reserve(words);
    for (int i = 0; i < words; i++) {
        const char* end = std::find(at, data.constEnd(), '\n');
        m_Words.append(QByteArray(at, end - at));
        m_Numbers.insert(m_Words.last(), i);
        at = end + 1;
    }
    m_Counts.resize(words);
    for (int i = 0; i < words; i++) {
        m_Counts[i] = i == k_Start ? 0 : count(*at);
        m_Total += m_Counts[i];
        at++;
    }

    m_Starts.assign(words + pairs + 1, 0);
    for (int i = 0; i < words + pairs; i++) {
        int number = 0, shift = 0;
        quint8 part;
        do {
            part = *at++;
            number |= (part & 127) << shift;
            shift += 7;
        } while (part & 128);
        m_Starts[i + 1] = m_Starts[i] + number;
    }
    m_Followers.resize(pairs + threes);
    for (quint16& follower : m_Followers) {
        follower = qFromLittleEndian<quint16>(at);
        at += 2;
    }
    m_FollowerCounts.assign(at, at + m_Followers.size());
    m_Totals.assign(words + pairs, 0);
    for (int i = 0; i < words + pairs; i++) {
        for (int j = m_Starts[i]; j < m_Starts[i + 1]; j++) {
            m_Totals[i] += count(m_FollowerCounts[j]);
        }
    }

    for (int i = 1; i < words; i++) {
        m_Alphabet.push_back(i);
    }
    std::sort(m_Alphabet.begin(), m_Alphabet.end(), [this](int a, int b) { return m_Words.at(a) < m_Words.at(b); });
    m_Places.assign(words, -1);
    m_Sums.assign(1, 0);
    for (int number : m_Alphabet) {
        m_Places[number] = m_Sums.size() - 1;
        m_Sums.push_back(m_Sums.back() + m_Counts[number]);
    }
}

int WordModel::findIn(int group, int word) const
{
    const auto end = m_Followers.begin() + m_Starts[group + 1];
    const auto found = std::lower_bound(m_Followers.begin() + m_Starts[group], end, word);
    return found == end || *found != word ? -1 : found - m_Followers.begin();
}

int WordModel::groupAfter(int first, int second) const
{
    int at = first == k_Unknown || second <= k_Start ? -1 : findIn(first, second);
    return at < 0 ? k_Unknown : m_Words.size() + at;
}

double WordModel::share(int word) const
{
    return ((word == k_Unknown ? 0 : m_Counts[word]) + k_UnknownCount) / (m_Total + k_More);
}

double WordModel::share(int group, int word, double otherwise) const
{
    if (group == k_Unknown || m_Starts[group] == m_Starts[group + 1]) {
        return otherwise;
    }
    const int at = word == k_Unknown ? -1 : findIn(group, word);
    const int different = m_Starts[group + 1] - m_Starts[group];
    return ((at < 0 ? 0 : count(m_FollowerCounts[at])) + different * otherwise) / (m_Totals[group] + different);
}

int WordModel::placeOf(const QByteArray& text) const
{
    return std::lower_bound(m_Alphabet.begin(), m_Alphabet.end(), text,
                            [this](int number, const QByteArray& text) { return m_Words.at(number) < text; }) - m_Alphabet.begin();
}

double WordModel::shareOfPlaces(int from, int to) const
{
    return (m_Sums[to] - m_Sums[from]) / (m_Total + k_More);
}

double WordModel::shareOfPlaces(int group, int from, int to, double otherwise) const
{
    if (group == k_Unknown || m_Starts[group] == m_Starts[group + 1]) {
        return otherwise;
    }
    double sum = 0;
    for (int at = m_Starts[group]; at < m_Starts[group + 1]; at++) {
        const int place = m_Places[m_Followers[at]];
        if (place >= from && place < to) {
            sum += count(m_FollowerCounts[at]);
        }
    }
    const int different = m_Starts[group + 1] - m_Starts[group];
    return (sum + different * otherwise) / (m_Totals[group] + different);
}
