#include "wordfixer.h"
#include "learnedwords.h"
#include "wordpredictor.h"

#include <QIODevice>

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// How much a mistake weighs against how likely the word is at this place
static constexpr float k_MistakeWeight = 13;
// Rarer words count as known, but nobody is likely to have meant them
static constexpr int k_MaxSuggestedRank = 45000;
// Leave out suggestions that are this much worse than the best one
static constexpr float k_MaxBehindBest = 8;

using Neighbors = std::array<std::array<bool, 128>, 128>;

static Neighbors findNeighbors()
{
    Neighbors neighbors = {};
    const QByteArray rows[] = { "qwertyuiop", "asdfghjkl", "zxcvbnm" };
    // Rows are shifted by half a key, and the lowest by another whole one because of Shift
    const float shift[] = { 0, 0.5f, 1.5f };
    for (int r1 = 0; r1 < 3; r1++) {
        for (int r2 = 0; r2 < 3; r2++) {
            for (int c1 = 0; c1 < rows[r1].size(); c1++) {
                for (int c2 = 0; c2 < rows[r2].size(); c2++) {
                    float dx = std::abs(c1 + shift[r1] - c2 - shift[r2]);
                    neighbors[rows[r1].at(c1)][rows[r2].at(c2)] = r1 == r2 ? dx == 1 : std::abs(r1 - r2) == 1 && dx < 1;
                }
            }
        }
    }
    return neighbors;
}

static bool areNeighbors(char a, char b)
{
    static const Neighbors s_Neighbors = findNeighbors();
    return (unsigned char)a < 128 && (unsigned char)b < 128 && s_Neighbors[(int)a][(int)b];
}

static bool isUpper(char c)
{
    return c >= 'A' && c <= 'Z';
}

WordFixer::WordFixer(QIODevice* words)
{
    while (!words->atEnd()) {
        QByteArray word = words->readLine().trimmed();
        if (!word.isEmpty() && word.size() <= k_MaxLength && !m_Ranks.contains(word)) {
            m_Ranks.insert(word, m_Ranks.size());
            m_ByLength[word.size()].append(word);
        }
    }
}

void WordFixer::setContext(const LearnedWords* learned, const WordPredictor* predictor)
{
    m_Learned = learned;
    m_Predictor = predictor;
}

bool WordFixer::isKnown(const QByteArray& word) const
{
    auto has = [this](const QByteArray& word) { return isInDictionary(word) || m_Learned->contains(word); };
    return has(word) || (word.endsWith("'s") && has(word.chopped(2)));
}

bool WordFixer::isOnlyApostrophe(const QByteArray& typed, const QByteArray& fix)
{
    return fix.size() == typed.size() + 1 &&
           QByteArray(fix).replace("'", "").toLower() == QByteArray(typed).replace("'", "").toLower();
}

QByteArray WordFixer::withApostrophe(const QByteArray& word) const
{
    for (int i = 1; i < word.size(); i++) {
        QByteArray marked = word.left(i) + '\'' + word.mid(i);
        if (m_Ranks.contains(marked)) {
            return marked;
        }
    }
    return {};
}

QList<QByteArray> WordFixer::suggest(const std::optional<QList<QByteArray>>& before, const QByteArray& typed, int limit) const
{
    QByteArray word = typed.toLower();
    // Names such as "iPhone" and "USB" are not typos
    bool hasWordCase = std::none_of(typed.cbegin() + qMin<qsizetype>(1, typed.size()), typed.cend(), isUpper);
    if (word.size() > k_MaxLength || !hasWordCase || isKnown(word)) {
        return {};
    }

    auto withCase = [&typed](QByteArray fix) {
        return isUpper(typed.at(0)) || fix.startsWith("i'") ? fix.left(1).toUpper() + fix.mid(1) : fix;
    };
    QList<QByteArray> result;
    const QByteArray marked = withApostrophe(word);
    if (!marked.isEmpty()) {
        result.append(withCase(marked));
    }
    if (word.size() < 3) {
        return result;
    }

    struct Candidate
    {
        QByteArray word;
        float cost;
        double score = 0;
    };
    std::vector<Candidate> found;

    const int length = word.size();
    float maxCost = length == 3 ? 0.7f : length == 4 ? 1.1f : length <= 7 ? 1.6f : 2.2f;
    for (int other = qMax(2, length - 2); other <= qMin(k_MaxLength, length + 2); other++) {
        for (const QByteArray& candidate : m_ByLength[other]) {
            int rank = m_Ranks.value(candidate);
            if (rank > k_MaxSuggestedRank) {
                break;
            }
            float cost = mistakes(word, candidate, maxCost);
            if (cost <= maxCost) {
                found.push_back({ candidate, cost });
            }
        }
    }
    const QList<QByteArray> newWords = m_Learned->newWords();
    for (const QByteArray& candidate : newWords) {
        if (std::abs(candidate.size() - length) <= 2) {
            float cost = mistakes(word, candidate, maxCost);
            if (cost <= maxCost) {
                found.push_back({ candidate, cost });
            }
        }
    }

    QList<QByteArray> meant;
    for (const Candidate& candidate : found) {
        meant.append(candidate.word);
    }
    const std::vector<double> chances = m_Predictor->chances(before, meant);
    for (size_t i = 0; i < found.size(); i++) {
        found[i].score = found[i].cost * k_MistakeWeight - chances[i];
    }
    std::stable_sort(found.begin(), found.end(), [](const Candidate& a, const Candidate& b) { return a.score < b.score; });

    for (const Candidate& candidate : found) {
        if (result.size() == limit || candidate.score > found.front().score + k_MaxBehindBest) {
            break;
        }
        if (candidate.word != marked) {
            result.append(withCase(m_Learned->form(candidate.word)));
        }
    }
    return result;
}

// A letter too many costs less if it is doubled or next to the one before or after it
static float extra(const QByteArray& typed, int at)
{
    char c = typed.at(at);
    for (int other = at - 1; other <= at + 1; other += 2) {
        if (other >= 0 && other < typed.size() && (typed.at(other) == c || areNeighbors(c, typed.at(other)))) {
            return 0.6f;
        }
    }
    return 1;
}

// A letter too few costs less if it is the second of two, or an apostrophe
static float missing(const QByteArray& meant, int at)
{
    char c = meant.at(at);
    return c == '\'' ? 0.2f : at > 0 && meant.at(at - 1) == c ? 0.5f : 0.9f;
}

float WordFixer::mistakes(const QByteArray& typed, const QByteArray& meant, float max)
{
    const int n = typed.size(), m = meant.size();
    // One more letter than the longest word that is looked at
    if (m > k_MaxLength + 2) {
        return max + 1;
    }

    float rows[3][k_MaxLength + 3] = {};
    float* beforeLast = rows[0];
    float* last = rows[1];
    float* row = rows[2];
    float lastBest = 0;
    for (int j = 1; j <= m; j++) {
        last[j] = last[j - 1] + missing(meant, j - 1);
    }
    for (int i = 1; i <= n; i++) {
        char t = typed.at(i - 1);
        const float extraCost = extra(typed, i - 1);
        row[0] = last[0] + extraCost;
        float best = row[0];
        for (int j = 1; j <= m; j++) {
            char c = meant.at(j - 1);
            float cost = last[j - 1] + (t == c ? 0 : areNeighbors(t, c) ? 0.6f : 1);
            cost = qMin(cost, last[j] + extraCost);
            cost = qMin(cost, row[j - 1] + missing(meant, j - 1));
            if (i > 1 && j > 1 && t == meant.at(j - 2) && typed.at(i - 2) == c && t != c) {
                cost = qMin(cost, beforeLast[j - 2] + 0.5f);
            }
            row[j] = cost;
            best = qMin(best, cost);
        }
        // Two swapped letters continue from the row before the last one
        if (qMin(best, lastBest) > max) {
            return best;
        }
        lastBest = best;
        float* spare = beforeLast;
        beforeLast = last;
        last = row;
        row = spare;
    }
    return last[m];
}
