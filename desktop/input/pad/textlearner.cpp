#include "textlearner.h"

TextLearner::TextLearner(TypedText* typed, Memory* memory)
    : m_Typed(typed),
      m_Memory(memory)
{
    typed->setOnForget([this](int length, bool finished) { learn(length, finished); });
}

void TextLearner::changed()
{
    m_SeenTo = qMin(m_SeenTo, m_Typed->length());
}

void TextLearner::replaced(const TypedText::Word& word)
{
    m_SeenTo = qMin(m_SeenTo, word.start);
}

int TextLearner::unseenFrom() const
{
    const QList<TypedText::Word> words = m_Typed->finishedWords();
    return words.isEmpty() || words.first().end <= m_SeenTo ? -1 : m_Typed->startOfPart(m_SeenTo);
}

void TextLearner::seen(int start, const QByteArray& text)
{
    if (start <= m_SeenTo && m_Typed->from(start).startsWith(text)) {
        m_SeenTo = qMax(m_SeenTo, start + (int)text.size());
    }
}

// Takes how much of the text is about to be forgotten, and whether the word at the end is one, because
// Enter came after it
void TextLearner::learn(int length, bool finished)
{
    const QList<TypedText::Word> words = m_Typed->allWords();
    bool seenBefore = false;
    for (int i = 0; i < words.size(); i++) {
        const TypedText::Word& word = words.at(i);
        const bool complete = word.end < m_Typed->length() || finished;
        // There is no time to ask about the last word before Enter, but it's in the same box as the one before
        const bool seen = word.end <= m_SeenTo || (i == words.size() - 1 && finished && seenBefore);
        if (seen && complete && word.end <= length) {
            m_Memory->learn(m_Typed->sentenceBefore(word), word.text);
        }
        seenBefore = word.end <= m_SeenTo;
    }
    // The rest stays, and is learned when it is forgotten
    m_SeenTo = qMax(0, m_SeenTo - length);
}
