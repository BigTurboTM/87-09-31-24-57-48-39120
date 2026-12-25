#include "padkeyboard.h"

PadKeyboard::PadKeyboard(PadOutput* output)
    : m_Output(output)
{
}

bool PadKeyboard::isActive(const PadKey* key) const
{
    return key->kind == PadKey::Kind::Modifier && m_Down.contains(key->vk) && !m_Spent.contains(key->vk) &&
           !(key->vk == PadKey::k_Shift && isShiftBrought());
}

bool PadKeyboard::isShiftActive() const
{
    return isShiftDown() && !m_Spent.contains(PadKey::k_Shift) && !isShiftBrought();
}

bool PadKeyboard::isShortcut() const
{
    return m_Down.contains(PadKey::k_Ctrl) || m_Down.contains(PadKey::k_Alt) || m_Down.contains(PadKey::k_Win);
}

void PadKeyboard::press(const PadKey* key)
{
    if (key->kind == PadKey::Kind::Modifier) {
        if (m_Spent.removeOne(key->vk)) {
            modifierUp(key->vk);
        }
        bool wasLatched = m_Latched.removeOne(key->vk);
        if (!wasLatched) {
            modifierDown(key->vk);
        }
        // A second tap ends the latch, so treat it as already used
        m_Held.insert(key->vk, wasLatched);
        return;
    }

    // The other thumb is still on it. Programs only take a key that goes up in between.
    if (m_Pressed.contains(key)) {
        release(key);
    }

    // The next letter must not inherit a modifier that the previous one used up
    releaseSpent();
    for (bool& used : m_Held) {
        used = true;
    }
    m_Spent.append(m_Latched);
    m_Latched.clear();

    bool addShift = key->impliesShift && !isShiftDown();
    if (addShift) {
        modifierDown(PadKey::k_Shift);
    }
    m_Pressed.insert(key, addShift);
    m_Output->key(key->vk, true);
}

void PadKeyboard::release(const PadKey* key)
{
    if (key->kind == PadKey::Kind::Modifier) {
        auto held = m_Held.constFind(key->vk);
        if (held == m_Held.constEnd()) {
            return;
        }
        bool used = held.value();
        m_Held.erase(held);
        if (used) {
            modifierUp(key->vk);
        }
        else {
            m_Latched.append(key->vk);
        }
        return;
    }

    auto pressed = m_Pressed.constFind(key);
    if (pressed == m_Pressed.constEnd()) {
        return;
    }
    bool addedShift = pressed.value();
    m_Pressed.erase(pressed);
    m_Output->key(key->vk, false);
    if (addedShift) {
        modifierUp(PadKey::k_Shift);
    }
    releaseSpent();
}

void PadKeyboard::type(char c)
{
    if (c == ' ') {
        type(PadKey::get("Space"), false);
        return;
    }
    bool isUpper = c >= 'A' && c <= 'Z';
    const PadKey* key = PadKey::get(QString(QLatin1Char(isUpper ? c - 'A' + 'a' : c)));
    if (key != nullptr) {
        type(key, isUpper || key->impliesShift);
    }
}

void PadKeyboard::type(const PadKey* key, bool shift)
{
    if (shift) {
        modifierDown(PadKey::k_Shift);
    }
    m_Output->key(key->vk, true);
    m_Output->key(key->vk, false);
    if (shift) {
        modifierUp(PadKey::k_Shift);
    }
}

void PadKeyboard::releaseAll()
{
    const auto pressed = m_Pressed.keys();
    for (const PadKey* key : pressed) {
        release(key);
    }
    const auto down = m_Down;
    for (int vk : down) {
        modifierUp(vk);
    }
    m_Held.clear();
    m_Latched.clear();
    m_Spent.clear();
}

void PadKeyboard::releaseSpent()
{
    const auto spent = m_Spent;
    m_Spent.clear();
    for (int vk : spent) {
        modifierUp(vk);
    }
}

void PadKeyboard::modifierDown(int vk)
{
    if (!m_Down.contains(vk)) {
        m_Down.append(vk);
        m_Output->key(vk, true);
    }
}

void PadKeyboard::modifierUp(int vk)
{
    if (m_Down.removeOne(vk)) {
        m_Output->key(vk, false);
    }
}
