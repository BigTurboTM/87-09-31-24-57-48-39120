#include "padkey.h"

#include <QHash>

namespace {

using Kind = PadKey::Kind;

QHash<QString, PadKey*> makeKeys()
{
    QHash<QString, PadKey*> keys;
    auto add = [&keys](const QString& name, Kind kind, const QString& label, const QString& shifted, int vk, bool impliesShift = false) {
        keys.insert(name, new PadKey { kind, label, shifted, vk, impliesShift });
    };
    auto normal = [&add](const QString& name, const QString& label, int vk) {
        add(name, Kind::Normal, label, label, vk);
    };
    // A key that types two characters, and the second one as a key of its own
    auto pair = [&add](char plain, char shifted, int vk) {
        const QString p { QLatin1Char(plain) }, s { QLatin1Char(shifted) };
        add(p, Kind::Normal, p, s, vk);
        add(s, Kind::Normal, s, s, vk, true);
    };

    for (char c = 'a'; c <= 'z'; c++) {
        const QString letter { QLatin1Char(c) };
        add(letter, Kind::Normal, letter, letter.toUpper(), c - 'a' + 'A');
    }
    const char* shiftedDigits = ")!@#$%^&*(";
    for (int i = 0; i <= 9; i++) {
        pair((char)('0' + i), shiftedDigits[i], '0' + i);
    }
    pair(';', ':', 0xBA);
    pair('=', '+', 0xBB);
    pair(',', '<', 0xBC);
    pair('-', '_', 0xBD);
    pair('.', '>', 0xBE);
    pair('/', '?', 0xBF);
    pair('`', '~', 0xC0);
    pair('[', '{', 0xDB);
    pair('\\', '|', 0xDC);
    pair(']', '}', 0xDD);
    pair('\'', '"', 0xDE);
    for (int i = 1; i <= 12; i++) {
        QString name = QString("F%1").arg(i);
        normal(name, name, 0x70 + i - 1);
    }
    const QList<std::pair<const char*, int>> named = {
        { "Esc", 0x1B }, { "Tab", 0x09 }, { "Bksp", 0x08 }, { "Del", 0x2E }, { "Enter", 0x0D },
        { "Home", 0x24 }, { "End", 0x23 }, { "PgUp", 0x21 }, { "PgDn", 0x22 },
    };
    for (const auto& key : named) {
        normal(key.first, key.first, key.second);
    }
    normal("Space", "", ' ');
    normal("Left", QChar(0x2190), 0x25);
    normal("Up", QChar(0x2191), 0x26);
    normal("Right", QChar(0x2192), 0x27);
    normal("Down", QChar(0x2193), 0x28);
    add("Shift", Kind::Modifier, "Shift", "Shift", PadKey::k_Shift);
    add("Ctrl", Kind::Modifier, "Ctrl", "Ctrl", PadKey::k_Ctrl);
    add("Alt", Kind::Modifier, "Alt", "Alt", PadKey::k_Alt);
    add("Win", Kind::Modifier, "Win", "Win", PadKey::k_Win);
    add("123", Kind::Symbols, "123", "123", 0);
    add("abc", Kind::Symbols, "abc", "abc", 0);
    for (const char* name : { "Apps", "Overview", "Resize", "Close" }) {
        add(name, Kind::Action, name, name, 0);
    }

    const std::pair<const char*, const char*> swipes[] = {
        // As on an iPad
        { "qwertyuiop", "1234567890" },
        { "asdfghjkl", "@#$&*()'\"" },
        { "zxcvbnm", "%-+=/;:" },
        { ",.", "!?" },
        // On the symbol page, what Shift gives
        { "1234567890", "!@#$%^&*()" },
        { "-=[]\\;'`/", "_+{}|:\"~?" },
    };
    for (const auto& [letters, symbols] : swipes) {
        for (int i = 0; letters[i]; i++) {
            keys[QString(QLatin1Char(letters[i]))]->swiped = keys[QString(QLatin1Char(symbols[i]))];
        }
    }
    return keys;
}

// A key name with an optional width, such as "Shift:1.5". "_" is a gap.
QList<PadLayout::Cell> parseRow(const char* row)
{
    QList<PadLayout::Cell> cells;
    const QStringList tokens = QString::fromLatin1(row).split(' ');
    for (const QString& token : tokens) {
        // A lone ":" is a key
        int colon = token.lastIndexOf(':');
        QString name = colon > 0 ? token.left(colon) : token;
        const PadKey* key = name == "_" ? nullptr : PadKey::get(name);
        Q_ASSERT(key != nullptr || name == "_");
        cells.append({ key, colon > 0 ? token.mid(colon + 1).toFloat() : 1.0f });
    }
    return cells;
}

}

char PadKey::character(bool shift) const
{
    if (vk == ' ') {
        return ' ';
    }
    const QString& typed = shift ? shiftedLabel : label;
    return kind == Kind::Normal && typed.size() == 1 && typed.at(0).unicode() < 128 ? typed.at(0).toLatin1() : 0;
}

const PadKey* PadKey::get(const QString& name)
{
    static const QHash<QString, PadKey*> s_Keys = makeKeys();
    return s_Keys.value(name);
}

const QList<PadLayout::Cell>* PadLayout::firstRow(bool symbols, bool bar)
{
    static const QList<Cell> s_Numbers = parseRow("1 2 3 4 5 6 7 8 9 0");
    static const QList<Cell> s_FunctionKeys = parseRow("F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12");
    return symbols ? &s_FunctionKeys : bar ? nullptr : &s_Numbers;
}

const QList<QList<PadLayout::Cell>>& PadLayout::rows(bool symbols)
{
    static const QList<QList<Cell>> s_Letters = {
        parseRow("q w e r t y u i o p"),
        parseRow("_:0.5 a s d f g h j k l _:0.5"),
        parseRow("Shift:1.5 z x c v b n m Bksp:1.5"),
        parseRow("123:1.4 Ctrl:1.2 Alt:1.1 , Space:3.6 . Enter:1.7"),
    };
    static const QList<QList<Cell>> s_Symbols = {
        parseRow("1 2 3 4 5 6 7 8 9 0"),
        parseRow("- = [ ] \\ ; ' ` / < >"),
        parseRow("Shift:1.5 Home End PgUp PgDn | ~ Del Bksp:1.5"),
        parseRow("abc:1.4 Ctrl:1.2 Alt:1.1 Left Up Down Right Space:1.6 Enter:1.7"),
    };
    return symbols ? s_Symbols : s_Letters;
}

const QList<PadLayout::Cell>& PadLayout::smallSymbolRow()
{
    static const QList<Cell> s_Row = parseRow("Esc Tab");
    return s_Row;
}

const QList<QList<PadLayout::Cell>>& PadLayout::digits()
{
    static const QList<QList<Cell>> s_Digits = {
        parseRow("1 2 3"),
        parseRow("4 5 6"),
        parseRow("7 8 9"),
        parseRow("Bksp 0 Enter"),
    };
    return s_Digits;
}

const QList<QList<const PadKey*>>& PadLayout::stripLeft()
{
    static const QList<QList<const PadKey*>> s_Columns = { { PadKey::get("Esc"), PadKey::get("Tab") } };
    return s_Columns;
}

const QList<QList<const PadKey*>>& PadLayout::stripRight()
{
    // Close is in the corner, like in most windows
    static const QList<QList<const PadKey*>> s_Columns = {
        { PadKey::get("Apps"), PadKey::get("Overview") },
        { PadKey::get("Close"), PadKey::get("Resize") },
    };
    return s_Columns;
}
