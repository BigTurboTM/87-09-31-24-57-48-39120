#include "learnedwords.h"

#include <QCryptographicHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMutexLocker>
#include <QUuid>

static constexpr int k_UsesOfNewWord = 3, k_UsesOfRow = 2;
static constexpr int k_MaxLength = 20;
// After this many words, all counts are halved, so that old habits fade
static constexpr int k_MaxTotal = 200000;
static constexpr int k_MaxSeen = 50000;

static QJsonObject toJson(const LearnedWords::Followers& followers)
{
    QJsonObject json;
    for (auto it = followers.counts.cbegin(); it != followers.counts.cend(); ++it) {
        json.insert(QString::fromLatin1(it.key()), it.value());
    }
    return json;
}

static LearnedWords::Followers toFollowers(const QJsonObject& json)
{
    LearnedWords::Followers followers;
    for (auto it = json.constBegin(); it != json.constEnd(); ++it) {
        followers.add(it.key().toLatin1(), it.value().toInt());
    }
    return followers;
}

void LearnedWords::Followers::add(const QByteArray& word, int count)
{
    counts[word] += count;
    total += count;
}

LearnedWords::LearnedWords(const Dictionary& dictionary)
    : m_Dictionary(dictionary),
      m_Salt(QUuid::createUuid().toByteArray(QUuid::WithoutBraces))
{
}

bool LearnedWords::load(const QByteArray& saved)
{
    QMutexLocker lock(&m_Mutex);
    const QJsonObject json = QJsonDocument::fromJson(saved).object();
    if (!json["words"].isObject()) {
        return false;
    }
    m_Words = toFollowers(json["words"].toObject());
    m_Forms.clear();
    m_After.clear();
    m_Seen.clear();
    m_SeenAt.clear();
    const QJsonObject forms = json["forms"].toObject(), after = json["after"].toObject();
    for (auto it = forms.constBegin(); it != forms.constEnd(); ++it) {
        m_Forms.insert(it.key().toLatin1(), it.value().toString().toLatin1());
    }
    for (auto it = after.constBegin(); it != after.constEnd(); ++it) {
        m_After.insert(it.key().toLatin1(), toFollowers(it.value().toObject()));
    }
    m_Salt = json["salt"].toString().toLatin1();
    const QJsonArray marks = json["seen"].toArray();
    for (int i = 0; i + 1 < marks.size(); i += 2) {
        m_Seen.push_back({ marks.at(i).toInt(), marks.at(i + 1).toInt() });
        m_SeenAt.insert(m_Seen.back().fingerprint, std::prev(m_Seen.end()));
    }
    return true;
}

QByteArray LearnedWords::save() const
{
    QMutexLocker lock(&m_Mutex);
    QJsonObject forms, after;
    for (auto it = m_Forms.cbegin(); it != m_Forms.cend(); ++it) {
        forms.insert(QString::fromLatin1(it.key()), QString::fromLatin1(it.value()));
    }
    for (auto it = m_After.cbegin(); it != m_After.cend(); ++it) {
        after.insert(QString::fromLatin1(it.key()), toJson(it.value()));
    }
    QJsonArray marks;
    for (const Mark& mark : m_Seen) {
        marks.append(mark.fingerprint);
        marks.append(mark.count);
    }
    return QJsonDocument(QJsonObject { { "words", toJson(m_Words) }, { "forms", forms }, { "after", after },
                                       { "salt", QString::fromLatin1(m_Salt) }, { "seen", marks } }).toJson(QJsonDocument::Compact);
}

void LearnedWords::halve()
{
    auto halveAll = [](Followers& followers) {
        followers.total = 0;
        for (auto it = followers.counts.begin(); it != followers.counts.end();) {
            it.value() /= 2;
            followers.total += it.value();
            it = it.value() == 0 ? followers.counts.erase(it) : std::next(it);
        }
    };
    halveAll(m_Words);
    for (auto it = m_After.begin(); it != m_After.end();) {
        halveAll(it.value());
        it = it.value().total == 0 ? m_After.erase(it) : std::next(it);
    }
    for (auto it = m_Forms.begin(); it != m_Forms.end();) {
        it = m_Words.counts.contains(it.key()) ? std::next(it) : m_Forms.erase(it);
    }
}

void LearnedWords::learn(const std::optional<Words>& before, const QByteArray& typed)
{
    QMutexLocker lock(&m_Mutex);
    const QByteArray word = typed.toLower();
    if (word.size() > k_MaxLength) {
        return;
    }
    const bool ordinary = isOrdinary(word);
    if (!ordinary && !contains(word)) {
        if (!isEnough(word, k_UsesOfNewWord)) {
            return;
        }
        addWord(word, k_UsesOfNewWord);
    }
    else {
        addWord(word, 1);
    }
    // The first word of a sentence has a capital letter anyway
    if (before && !before->isEmpty()) {
        if (typed == word) {
            m_Forms.remove(word);
        }
        else if (!ordinary || typed == m_Forms.value(word) || isEnough("form " + typed, k_UsesOfNewWord)) {
            m_Forms.insert(word, typed);
        }
    }

    if (before) {
        const int size = before->size();
        const QByteArray last = size == 0 ? k_Start : before->last().toLower();
        if (size == 0 || isKnown(last)) {
            addRow(last, word);
            const QByteArray first = size < 2 ? k_Start : before->at(size - 2).toLower();
            if (size == 1 || (size > 1 && isKnown(first))) {
                addRow(first + ' ' + last, word);
            }
        }
    }
    if (m_Words.total > k_MaxTotal) {
        halve();
    }
}

void LearnedWords::accept(const QByteArray& typed)
{
    QMutexLocker lock(&m_Mutex);
    const QByteArray word = typed.toLower();
    if (word.size() <= k_MaxLength && !contains(word)) {
        addWord(word, k_UsesOfNewWord);
        if (typed.mid(1) != word.mid(1)) {
            m_Forms.insert(word, typed);
        }
    }
}

void LearnedWords::undone(const QByteArray& typed)
{
    QMutexLocker lock(&m_Mutex);
    if (isEnough("undone " + typed.toLower(), 2)) {
        accept(typed);
    }
}

void LearnedWords::addWord(const QByteArray& word, int count)
{
    m_Words.add(word, count);
}

void LearnedWords::addRow(const QByteArray& before, const QByteArray& word)
{
    const auto known = m_After.constFind(before);
    int count = 1;
    if (known == m_After.constEnd() || !known->counts.contains(word)) {
        if (!isEnough(before + ' ' + word, k_UsesOfRow)) {
            return;
        }
        count = k_UsesOfRow;
    }
    m_After[before].add(word, count);
}

// Notes one more use, and forgets about it once there were enough
bool LearnedWords::isEnough(const QByteArray& text, int uses)
{
    const QByteArray hash = QCryptographicHash::hash(m_Salt + text, QCryptographicHash::Sha256);
    // Short enough that other words have the same one, long enough that they are rarely typed
    const int fingerprint = (quint8)hash.at(0) << 16 | (quint8)hash.at(1) << 8 | (quint8)hash.at(2);
    int count = 1;
    const auto before = m_SeenAt.constFind(fingerprint);
    if (before != m_SeenAt.constEnd()) {
        count += before.value()->count;
        m_Seen.erase(before.value());
        m_SeenAt.erase(before);
    }
    if (count >= uses) {
        return true;
    }
    m_Seen.push_back({ fingerprint, count });
    m_SeenAt.insert(fingerprint, std::prev(m_Seen.end()));
    if (m_Seen.size() > k_MaxSeen) {
        m_SeenAt.remove(m_Seen.front().fingerprint);
        m_Seen.pop_front();
    }
    return false;
}

bool LearnedWords::isOrdinary(const QByteArray& word) const
{
    return m_Dictionary(word) || (word.endsWith("'s") && m_Dictionary(word.chopped(2)));
}

bool LearnedWords::isKnown(const QByteArray& word) const
{
    return isOrdinary(word) || contains(word);
}

bool LearnedWords::contains(const QByteArray& word) const
{
    QMutexLocker lock(&m_Mutex);
    return m_Words.counts.contains(word);
}

LearnedWords::Words LearnedWords::newWords() const
{
    QMutexLocker lock(&m_Mutex);
    Words words;
    for (auto it = m_Words.counts.cbegin(); it != m_Words.counts.cend(); ++it) {
        if (!m_Dictionary(it.key())) {
            words.append(it.key());
        }
    }
    return words;
}

QByteArray LearnedWords::form(const QByteArray& word) const
{
    QMutexLocker lock(&m_Mutex);
    return m_Forms.value(word, word);
}

const LearnedWords::Followers* LearnedWords::after(const QByteArray& before) const
{
    const auto found = m_After.constFind(before);
    return found == m_After.constEnd() ? nullptr : &found.value();
}

void LearnedWords::forget()
{
    QMutexLocker lock(&m_Mutex);
    m_Words = Followers();
    m_Forms.clear();
    m_After.clear();
    m_Seen.clear();
    m_SeenAt.clear();
}
