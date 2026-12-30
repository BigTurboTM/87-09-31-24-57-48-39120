#pragma once

#include <QList>
#include <QString>

// One key of the keyboard on the bottom screen. Key codes are Windows virtual keys on a US layout.
struct PadKey
{
    enum class Kind { Normal, Modifier, Symbols, Action };

    static constexpr int k_Shift = 0xA0, k_Ctrl = 0xA2, k_Alt = 0xA4, k_Win = 0x5B;

    Kind kind;
    QString label;
    QString shiftedLabel;
    int vk;
    // The key only exists with Shift held, such as "!" on the symbol page
    bool impliesShift;
    // What a swipe down on this key types, or null
    const PadKey* swiped = nullptr;

    // Named keys are drawn darker and with smaller text than the keys that type one character
    bool isNamed() const { return label.size() > 1 || vk == ' '; }

    // The character that the key types, or 0 for other keys
    char character(bool shift) const;

    // Keys live as long as the program, so pointers to them can be compared.
    // Null if there's no key with this name.
    static const PadKey* get(const QString& name);
};

// Rows of keys and how wide they are next to each other.
//
// Comfortable typing comes first: letters are as wide as the screen allows and about 9 mm tall on
// the AYN Thor, where the trackpad is a strip above them.
namespace PadLayout
{
    struct Cell
    {
        const PadKey* key; // Null for a gap
        float weight;
    };

    // Share of the height that the trackpad strip takes
    constexpr float k_StripShare = 0.22f;

    // The height of the bar with suggestions, and of the row in its place on the symbol page, next to
    // a row of letters
    constexpr float k_BarHeight = 0.75f;

    // The upper row, or null where the bar with suggestions goes
    const QList<Cell>* firstRow(bool symbols, bool bar);
    // The rows under the first one
    const QList<QList<Cell>>& rows(bool symbols);
    // What the small keyboard has above its symbols
    const QList<Cell>& smallSymbolRow();
    // In place of all of them, for a PIN
    const QList<QList<Cell>>& digits();

    // The columns of keys beside the strip, each from top to bottom
    const QList<QList<const PadKey*>>& stripLeft();
    const QList<QList<const PadKey*>>& stripRight();
}
