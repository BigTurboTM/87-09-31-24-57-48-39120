#include "aim.h"

#include <QJsonArray>

#include <cmath>
#include <limits>

// How far touches spread around the place that a thumb aims for, about 1.6 mm on a phone
static constexpr qreal k_Spread = 2.3;
// This share of a key's width and height, in its middle, is only for this key
static constexpr qreal k_Middle = 0.5;
// Only keys this close to a touch can be meant
static constexpr qreal k_Reach = 2.5;
// How far a landing place can be from the middle of its key
static constexpr qreal k_MostX = 2, k_MostY = 3;
// Counts as this many touches in the middle, so that a few don't change much
static constexpr double k_Careful = 15;
// Older touches count for half after this many
static constexpr int k_MostCounted = 200;
// Touches farther from a letter weren't meant for it
static constexpr qreal k_FarX = 9, k_FarY = 12;
// How much any letter can come next, because people also type names and nonsense
static constexpr double k_Anything = 0.2;
static constexpr int k_LongestWord = 40;

QByteArray Aim::Taps::letters() const
{
    QByteArray letters;
    for (const Tap& tap : taps) {
        letters.append(tap.letter);
    }
    return letters;
}

QPointF Aim::Landing::mean() const
{
    return { qBound(-k_MostX, x / (count + k_Careful), k_MostX), qBound(-k_MostY, y / (count + k_Careful), k_MostY) };
}

char Aim::choose(char nearest, QPointF at) const
{
    const auto own = m_Places.constFind(nearest);
    if (own == m_Places.constEnd()) {
        return nearest;
    }
    const QPointF fromMiddle = at - own->center();
    if (std::abs(fromMiddle.x()) < k_Middle / 2 * own->width() && std::abs(fromMiddle.y()) < k_Middle / 2 * own->height()) {
        return nearest;
    }

    QByteArray near;
    for (auto it = m_Places.constBegin(); it != m_Places.constEnd(); ++it) {
        const qreal dx = qMax(0.0, qMax(it->left() - at.x(), at.x() - it->right()));
        const qreal dy = qMax(0.0, qMax(it->top() - at.y(), at.y() - it->bottom()));
        if (it.key() == nearest || std::hypot(dx, dy) <= k_Reach) {
            near.append(it.key());
        }
    }
    if (near.size() == 1) {
        return nearest;
    }
    const std::vector<double> chances = m_Language ? m_Language(near) : std::vector<double>();
    char best = nearest;
    double bestScore = -std::numeric_limits<double>::infinity();
    for (int i = 0; i < near.size(); i++) {
        const QPointF away = at - m_Places.value(near.at(i)).center() - m_Landings.value(near.at(i)).mean();
        double score = -QPointF::dotProduct(away, away) / (2 * k_Spread * k_Spread);
        if (!chances.empty()) {
            score += std::log((1 - k_Anything) * chances[i] + k_Anything / 26);
        }
        if (score > bestScore) {
            bestScore = score;
            best = near.at(i);
        }
    }
    return best;
}

void Aim::typed(char letter, QPointF at)
{
    if (m_Word.taps.size() >= k_LongestWord) {
        return;
    }
    Tap tap { letter, {} };
    for (auto it = m_Places.constBegin(); it != m_Places.constEnd(); ++it) {
        const QPointF away = at - it->center();
        if (std::abs(away.x()) <= k_FarX && std::abs(away.y()) <= k_FarY) {
            tap.away.insert(it.key(), away);
        }
    }
    m_Word.taps.append(tap);
}

void Aim::deleted()
{
    if (!m_Word.taps.isEmpty()) {
        m_Word.taps.removeLast();
    }
}

Aim::Taps Aim::takeWord()
{
    return std::exchange(m_Word, {});
}

void Aim::learn(const Taps& taps, const QByteArray& meant)
{
    const QByteArray letters = meant.toLower().replace("'", "");
    if (letters.size() != taps.taps.size() && !letters.startsWith(taps.letters())) {
        // It isn't clear which touch was for which letter
        return;
    }
    for (int i = 0; i < taps.taps.size(); i++) {
        const auto away = taps.taps.at(i).away.constFind(letters.at(i));
        if (away == taps.taps.at(i).away.constEnd()) {
            continue;
        }
        Landing& landing = m_Landings[letters.at(i)];
        landing.count++;
        landing.x += away->x();
        landing.y += away->y();
        if (landing.count > k_MostCounted) {
            landing.count /= 2;
            landing.x /= 2;
            landing.y /= 2;
        }
    }
}

void Aim::forget()
{
    m_Landings.clear();
    m_Word = {};
}

QJsonObject Aim::toJson() const
{
    QJsonObject json;
    for (auto it = m_Landings.constBegin(); it != m_Landings.constEnd(); ++it) {
        json.insert(QString(QLatin1Char(it.key())), QJsonArray { it->count, it->x, it->y });
    }
    return json;
}

bool Aim::read(const QJsonObject& json)
{
    QHash<char, Landing> landings;
    for (auto it = json.constBegin(); it != json.constEnd(); ++it) {
        const QJsonArray numbers = it.value().toArray();
        if (it.key().size() != 1 || numbers.size() != 3) {
            return false;
        }
        landings.insert(it.key().at(0).toLatin1(), { numbers.at(0).toDouble(), numbers.at(1).toDouble(), numbers.at(2).toDouble() });
    }
    m_Landings = landings;
    return true;
}
