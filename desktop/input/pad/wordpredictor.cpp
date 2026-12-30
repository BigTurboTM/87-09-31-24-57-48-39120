#include "wordpredictor.h"
#include "learnedwords.h"
#include "wordmodel.h"

#include <QHash>
#include <QMutexLocker>
#include <QSet>

#include <algorithm>
#include <cmath>

// How much someone's own words can count for
static constexpr double k_MaxOwnWeight = 0.6;
// They count for half of that after this many words, or after this many right after the one or two before
static constexpr double k_HalfAfter = 1000, k_HalfAfterOne = 8, k_HalfAfterTwo = 2;

WordPredictor::WordPredictor(const WordModel* model, const LearnedWords* learned)
    : m_Model(model),
      m_Learned(learned)
{
}

// Says how likely words are at one place in a text. Hold the mutex of the learned words while using it.
class WordPredictor::Place
{
public:
    Place(const WordModel& model, const LearnedWords& learned, const std::optional<Words>& before)
        : model(model),
          own(learned.words())
    {
        if (before) {
            const int size = before->size();
            const QByteArray last = size == 0 ? LearnedWords::k_Start : before->last().toLower();
            const int lastNumber = model.find(last);
            afterOne = model.groupAfter(lastNumber);
            ownAfterOne = learned.after(last);
            if (size > 0) {
                const QByteArray first = size == 1 ? LearnedWords::k_Start : before->at(size - 2).toLower();
                afterTwo = model.groupAfter(model.find(first), lastNumber);
                ownAfterTwo = learned.after(first + ' ' + last);
            }
        }
        m_OwnWeight = k_MaxOwnWeight * std::max({ weight(&own, k_HalfAfter), weight(ownAfterOne, k_HalfAfterOne),
                                                  weight(ownAfterTwo, k_HalfAfterTwo) });
    }

    double chance(const QByteArray& word, int number) const
    {
        const double anywhere = model.share(number);
        const double chance = model.share(afterTwo, number, model.share(afterOne, number, anywhere));
        if (m_OwnWeight == 0) {
            return chance;
        }
        const double ownChance = share(ownAfterTwo, word, share(ownAfterOne, word, share(&own, word, anywhere)));
        return (1 - m_OwnWeight) * chance + m_OwnWeight * ownChance;
    }

    // How likely any word with this start is. All shares are sums, so they can be added up group by group.
    double chanceOfStart(const QByteArray& start) const
    {
        const int from = model.placeOf(start), to = model.placeOf(start + '~');
        const double anywhere = model.shareOfPlaces(from, to);
        const double chance = model.shareOfPlaces(afterTwo, from, to, model.shareOfPlaces(afterOne, from, to, anywhere));
        if (m_OwnWeight == 0) {
            return chance;
        }
        const double ownChance = shareOfStart(ownAfterTwo, start, shareOfStart(ownAfterOne, start, shareOfStart(&own, start, anywhere)));
        return (1 - m_OwnWeight) * chance + m_OwnWeight * ownChance;
    }

    const WordModel& model;
    const LearnedWords::Followers& own;
    int afterOne = WordModel::k_Unknown, afterTwo = WordModel::k_Unknown;
    const LearnedWords::Followers *ownAfterOne = nullptr, *ownAfterTwo = nullptr;

private:
    static double weight(const LearnedWords::Followers* group, double half)
    {
        return group == nullptr ? 0 : group->total / (group->total + half);
    }

    static double share(const LearnedWords::Followers* group, const QByteArray& word, double otherwise)
    {
        if (group == nullptr) {
            return otherwise;
        }
        const int different = group->counts.size();
        return (group->counts.value(word) + different * otherwise) / (group->total + different);
    }

    static double shareOfStart(const LearnedWords::Followers* group, const QByteArray& start, double otherwise)
    {
        if (group == nullptr || group->counts.isEmpty()) {
            return otherwise;
        }
        int count = 0;
        for (auto it = group->counts.cbegin(); it != group->counts.cend(); ++it) {
            if (it.key().startsWith(start)) {
                count += it.value();
            }
        }
        const int different = group->counts.size();
        return (count + different * otherwise) / (group->total + different);
    }

    double m_OwnWeight;
};

WordPredictor::Words WordPredictor::predict(const std::optional<Words>& before, const QByteArray& start, int limit) const
{
    static const QSet<QByteArray> s_Names = {
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "april",
        "june", "july", "september", "october", "november", "december", "english", "american"
    };

    const QByteArray prefix = start.toLower();
    std::vector<std::pair<double, QByteArray>> ranked;
    {
        QMutexLocker lock(m_Learned->mutex());
        const Place place(*m_Model, *m_Learned, before);
        QHash<QByteArray, double> chances;
        auto addNumber = [&](int number) {
            const QByteArray& word = m_Model->word(number);
            if (!chances.contains(word)) {
                chances.insert(word, place.chance(word, number));
            }
        };

        // Every word with this start, or the most common ones and those that follow if anything is possible
        if (prefix.isEmpty()) {
            for (int number = 1; number < qMin(50, m_Model->size()); number++) {
                addNumber(number);
            }
            for (int group : { place.afterOne, place.afterTwo }) {
                for (int at = m_Model->groupStart(group); at < m_Model->groupEnd(group); at++) {
                    addNumber(m_Model->follower(at));
                }
            }
        }
        else {
            const int end = m_Model->placeOf(prefix + '~');
            for (int at = m_Model->placeOf(prefix); at < end; at++) {
                addNumber(m_Model->atPlace(at));
            }
        }
        for (const LearnedWords::Followers* own : { &place.own, place.ownAfterOne, place.ownAfterTwo }) {
            if (own != nullptr) {
                for (auto it = own->counts.cbegin(); it != own->counts.cend(); ++it) {
                    if (it.key().startsWith(prefix) && !chances.contains(it.key())) {
                        chances.insert(it.key(), place.chance(it.key(), m_Model->find(it.key())));
                    }
                }
            }
        }
        chances.remove(prefix);
        for (auto it = chances.cbegin(); it != chances.cend(); ++it) {
            // The highest chance first, and always the same order
            ranked.push_back({ -it.value(), it.key() });
        }
    }
    const int count = qMin<int>(limit, ranked.size());
    std::partial_sort(ranked.begin(), ranked.begin() + count, ranked.end());

    const bool upperCase = start.isEmpty() ? before && before->isEmpty() : start.at(0) >= 'A' && start.at(0) <= 'Z';
    Words result;
    for (int i = 0; i < count; i++) {
        QByteArray word = m_Learned->form(ranked[i].second);
        if (upperCase || word == "i" || word.startsWith("i'") || s_Names.contains(word)) {
            word = word.left(1).toUpper() + word.mid(1);
        }
        result.append(word);
    }
    return result;
}

std::vector<double> WordPredictor::chances(const std::optional<Words>& before, const Words& words) const
{
    QMutexLocker lock(m_Learned->mutex());
    const Place place(*m_Model, *m_Learned, before);
    std::vector<double> result;
    for (const QByteArray& word : words) {
        result.push_back(std::log(place.chance(word, m_Model->find(word))));
    }
    return result;
}

std::vector<double> WordPredictor::nextLetters(const std::optional<Words>& before, const QByteArray& start,
                                               const QByteArray& letters) const
{
    const QByteArray prefix = start.toLower();
    QMutexLocker lock(m_Learned->mutex());
    const Place place(*m_Model, *m_Learned, before);
    const double all = place.chanceOfStart(prefix);
    std::vector<double> result;
    for (int i = 0; all > 0 && i < letters.size(); i++) {
        result.push_back(place.chanceOfStart(prefix + letters.at(i)) / all);
    }
    return result;
}
