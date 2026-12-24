#include "typedtext.h"
#include "padkey.h"

static constexpr int k_MaxLength = 1000;
static const QByteArray k_AfterWord = ".,!?;:)\"";
static const QByteArray k_BeforeWord = "(\"";

static bool isLetter(char c)
{
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '\'';
}

void TypedText::onKey(const PadKey* key, bool shift, bool otherModifier)
{
    if (key->vk == PadKey::k_Shift || key->vk == PadKey::k_Ctrl) {
        // These do nothing on their own, but Alt and Win open menus
        return;
    }

    char c = key->character(shift);
    if (otherModifier) {
        // A shortcut can do anything
        reset(true);
    }
    else if (key->vk == 0x08) {
        if (!m_Text.isEmpty()) {
            m_Text.chop(1);
        }
        else {
            m_StartsWord = false;
        }
    }
    else if (c == 0) {
        // The arrow keys and Home, End, PgUp, PgDn and Del may lead into a word. Enter, Tab, Win
        // and the like lead to a new place.
        reset(!((key->vk >= 0x21 && key->vk <= 0x28) || key->vk == 0x2E));
    }
    else {
        append(c);
    }
}

void TypedText::append(char c)
{
    m_Text.append(c);
    if (m_Text.size() > k_MaxLength) {
        m_Text.remove(0, m_Text.size() - k_MaxLength / 2);
        m_StartsWord = false;
        m_Generation++;
    }
}

void TypedText::reset(bool startsWord)
{
    m_Text.clear();
    m_Generation++;
    m_StartsWord = startsWord;
}

void TypedText::replace(const Word& word, const QByteArray& replacement)
{
    m_Text.replace(word.start, word.end - word.start, replacement);
}

bool TypedText::contains(const Word& word) const
{
    return word.end <= m_Text.size() && m_Text.mid(word.start, word.end - word.start) == word.text;
}

QList<TypedText::Word> TypedText::finishedWords() const
{
    QList<Word> words;
    int end = m_Text.size();
    while (end > 0) {
        int start = m_Text.lastIndexOf(' ', end - 1) + 1;
        Word word;
        // Without anything after it, the word at the cursor isn't finished
        if (wordBetween(start, end, &word) && word.end < m_Text.size()) {
            words.append(word);
        }
        end = start - 1;
    }
    return words;
}

// Finds the word in a part without spaces. Returns false if the part is something else.
bool TypedText::wordBetween(int start, int end, Word* word) const
{
    if (start == 0 && !m_StartsWord) {
        return false;
    }
    while (start < end && k_BeforeWord.contains(m_Text.at(start))) {
        start++;
    }
    while (start < end && k_AfterWord.contains(m_Text.at(end - 1))) {
        end--;
    }
    for (int i = start; i < end; i++) {
        if (!isLetter(m_Text.at(i))) {
            return false;
        }
    }
    *word = { m_Text.mid(start, end - start), start, end };
    return start < end;
}

bool TypedText::isLast(const Word& word) const
{
    int at = word.end;
    while (at < m_Text.size() && !isLetter(m_Text.at(at))) {
        if (!k_AfterWord.contains(m_Text.at(at)) && m_Text.at(at) != ' ') {
            return false;
        }
        at++;
    }
    while (at < m_Text.size() && isLetter(m_Text.at(at))) {
        at++;
    }
    return at == m_Text.size();
}
