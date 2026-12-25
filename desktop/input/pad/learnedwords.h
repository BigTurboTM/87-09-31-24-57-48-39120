#pragma once

#include <QByteArray>
#include <QHash>
#include <QList>
#include <QRecursiveMutex>

#include <functional>
#include <list>
#include <optional>

// The words someone uses, and which ones they put after which.
//
// What someone types can hold secrets. A word that isn't in the dictionary only counts after its third
// use, and words in a row after their second. Until then there is only a short fingerprint of them, which
// many other words share.
//
// Can be used on several threads.
class LearnedWords
{
public:
    // Stands for what is before the first word of a sentence
    static constexpr char k_Start[] = "^";

    using Dictionary = std::function<bool(const QByteArray&)>;
    using Words = QList<QByteArray>;

    // The words that came after another one or two
    struct Followers
    {
        QHash<QByteArray, int> counts;
        int total = 0;

        void add(const QByteArray& word, int count);
    };

    // The dictionary says whether a word in lower case is an ordinary one
    explicit LearnedWords(const Dictionary& dictionary);

    // Returns false if this isn't what save wrote
    bool load(const QByteArray& saved);
    QByteArray save() const;

    // Counts a word that was typed. Takes the words before it in this sentence, oldest first, or
    // nothing if they aren't known.
    void learn(const std::optional<Words>& before, const QByteArray& typed);
    // Someone said that a word is right the way it is, so it doesn't need more uses
    void accept(const QByteArray& typed);
    // Someone took back a fix. The second time, the word is right the way it is.
    void undone(const QByteArray& typed);
    // Forgets everything
    void forget();

    // Whether someone uses this word, in lower case
    bool contains(const QByteArray& word) const;
    // Someone's words that the dictionary doesn't have
    Words newWords() const;
    // How someone writes a word in the middle of a sentence
    QByteArray form(const QByteArray& word) const;

    // Hold this while using what the next two return
    QRecursiveMutex* mutex() const { return &m_Mutex; }
    const Followers& words() const { return m_Words; }
    // The words that came after this one or these two, or null
    const Followers* after(const QByteArray& before) const;

private:
    void halve();
    void addWord(const QByteArray& word, int count);
    void addRow(const QByteArray& before, const QByteArray& word);
    bool isEnough(const QByteArray& text, int uses);
    bool isOrdinary(const QByteArray& word) const;
    bool isKnown(const QByteArray& word) const;

    mutable QRecursiveMutex m_Mutex;
    Dictionary m_Dictionary;
    Followers m_Words;
    // How words are written, if not in lower case
    QHash<QByteArray, QByteArray> m_Forms;
    // By the one or two words before, with a space between them
    QHash<QByteArray, Followers> m_After;

    // How often something was used that doesn't count yet, by its fingerprint. The oldest first.
    struct Mark
    {
        int fingerprint, count;
    };
    std::list<Mark> m_Seen;
    QHash<int, std::list<Mark>::iterator> m_SeenAt;
    QByteArray m_Salt;
};
