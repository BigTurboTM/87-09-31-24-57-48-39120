#pragma once

#include "padkey.h"
#include "padoutput.h"

#include <QHash>

// Turns key presses on the bottom screen into key events.
//
// A modifier works two ways. Held with another key it acts like a real one. Tapped on its own it
// stays down for the next key, and tapping it again lets it go.
class PadKeyboard
{
public:
    explicit PadKeyboard(PadOutput* output);

    bool isActive(const PadKey* key) const;
    bool isShiftActive() const;
    // True if no key is down and no modifier waits for the next one
    bool isIdle() const { return m_Down.isEmpty() && m_Pressed.isEmpty() && m_Latched.isEmpty(); }

    void press(const PadKey* key);
    void release(const PadKey* key);

    // True if the last key that was pressed got Shift
    bool isShiftDown() const { return m_Down.contains(PadKey::k_Shift); }

    // True if the last key that was pressed got a modifier that makes it a shortcut
    bool isShortcut() const;

    // Types a character that is on the keyboard
    void type(char c);

    // Presses a key and lets it go. No other key or modifier may be down.
    void type(const PadKey* key, bool shift);

    // Lets go of everything, so that no key stays down
    void releaseAll();

private:
    // Shift is only down for a symbol that needs it
    bool isShiftBrought() const { return m_Pressed.values().contains(true); }

    void releaseSpent();
    void modifierDown(int vk);
    void modifierUp(int vk);

    PadOutput* m_Output;

    // These hold key codes, in the order that they were pressed

    // Modifiers that programs see as down
    QList<int> m_Down;
    // Modifiers waiting for the next key
    QList<int> m_Latched;
    // Latched modifiers that a key has used and that go up with it
    QList<int> m_Spent;

    // Modifiers under a finger, and whether another key was pressed meanwhile
    QHash<int, bool> m_Held;
    // Keys that are down, by whether they brought Shift with them
    QHash<const PadKey*, bool> m_Pressed;
};
