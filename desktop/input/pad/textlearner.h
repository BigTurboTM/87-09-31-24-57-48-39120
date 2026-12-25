#pragma once

#include "typedtext.h"

// Decides which of the typed words may be learned: only those that a program says are in front
// of the cursor. Password boxes never say so, and neither do programs that don't show what is typed.
//
// Words are learned once the text is over, because until then they can still be corrected.
class TextLearner
{
public:
    class Memory
    {
    public:
        virtual ~Memory() = default;

        // Takes the words before it in this sentence, oldest first, or nothing if they aren't known
        virtual void learn(const std::optional<QList<QByteArray>>& before, const QByteArray& word) = 0;
    };

    // Both have to live longer
    TextLearner(TypedText* typed, Memory* memory);

    // Call it when the text has changed at the end. What is typed there now is new.
    void changed();
    // Call it when something else was put in place of a word
    void replaced(const TypedText::Word& word);

    // Where the text starts that the program has to be asked about, or -1 if it wouldn't
    // tell anything new
    int unseenFrom() const;
    // The program has this text in front of the cursor. It may be a little older than what is typed now.
    void seen(int start, const QByteArray& text);

private:
    void learn(int length, bool finished);

    TypedText* m_Typed;
    Memory* m_Memory;
    // The program had the text up to here
    int m_SeenTo = 0;
};
