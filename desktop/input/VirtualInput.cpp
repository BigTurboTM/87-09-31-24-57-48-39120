#include "VirtualInput.h"

#include "Globals.h"

#include <QGuiApplication>
#include <QScreen>
#include <cstdlib>
#include <cstring>
#include <linux/input-event-codes.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>

#include "virtual-keyboard-unstable-v1.h"
#include "wlr-virtual-pointer-unstable-v1.h"

namespace {

QNativeInterface::QWaylandApplication *wayland() {
    return qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
}

} // namespace

VirtualInput::VirtualInput(QObject *parent) : InputSink(parent) {
    m_clock.start();
    if (!wayland())
        return;
    m_keyboardManager = static_cast<zwp_virtual_keyboard_manager_v1 *>(
        Globals::bind(&zwp_virtual_keyboard_manager_v1_interface, 1));
    m_pointerManager = static_cast<zwlr_virtual_pointer_manager_v1 *>(
        Globals::bind(&zwlr_virtual_pointer_manager_v1_interface, 2));
    if (!m_keyboardManager || !createKeyboard())
        qWarning("The compositor doesn't take keys from us");
    if (!m_pointerManager)
        qWarning("The compositor doesn't take pointer moves from us");
    connect(qGuiApp, &QGuiApplication::screenAdded, this, &VirtualInput::destroyPointer);
    connect(qGuiApp, &QGuiApplication::screenRemoved, this, &VirtualInput::destroyPointer);
}

VirtualInput::~VirtualInput() {
    // Without a connection, Qt has cleaned up already.
    if (qGuiApp && wayland()) {
        destroyPointer();
        if (m_focusPointer)
            zwlr_virtual_pointer_v1_destroy(m_focusPointer);
        if (m_keyboard)
            zwp_virtual_keyboard_v1_destroy(m_keyboard);
        if (m_keyboardManager)
            zwp_virtual_keyboard_manager_v1_destroy(m_keyboardManager);
        if (m_pointerManager)
            zwlr_virtual_pointer_manager_v1_destroy(m_pointerManager);
    }
    xkb_state_unref(m_state);
    xkb_context_unref(m_xkb);
}

bool VirtualInput::createKeyboard() {
    const xkb_rule_names names = {.rules = "evdev", .model = "pc105", .layout = "us", .variant = "", .options = ""};
    m_xkb = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    xkb_keymap *keymap = m_xkb ? xkb_keymap_new_from_names(m_xkb, &names, XKB_KEYMAP_COMPILE_NO_FLAGS) : nullptr;
    if (!keymap)
        return false;
    m_state = xkb_state_new(keymap);
    char *text = xkb_keymap_get_as_string(keymap, XKB_KEYMAP_FORMAT_TEXT_V1);
    xkb_keymap_unref(keymap);
    const size_t size = strlen(text) + 1;
    const int fd = memfd_create("thor-keymap", MFD_CLOEXEC);
    const bool written = fd >= 0 && write(fd, text, size) == static_cast<ssize_t>(size);
    free(text);
    if (written) {
        m_keyboard = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(m_keyboardManager, wayland()->seat());
        zwp_virtual_keyboard_v1_keymap(m_keyboard, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, fd, size);
        // If we stopped in the middle of a key, programs still repeat it.
        for (int code = KEY_ESC; code <= KEY_DELETE; code++)
            zwp_virtual_keyboard_v1_key(m_keyboard, time(), code, WL_KEYBOARD_KEY_STATE_RELEASED);
        zwp_virtual_keyboard_v1_modifiers(m_keyboard, 0, 0, 0, 0);
        flush();
    }
    if (fd >= 0)
        close(fd);
    return written;
}

void VirtualInput::setScreen(const QString &screen) {
    if (m_screen == screen)
        return;
    m_screen = screen;
    destroyPointer();
    emit screenChanged();
}

void VirtualInput::createPointer() {
    if (m_pointer || !m_pointerManager)
        return;
    wl_output *output = nullptr;
    for (QScreen *candidate : qGuiApp->screens())
        if (candidate->name() == m_screen)
            if (auto *native = candidate->nativeInterface<QNativeInterface::QWaylandScreen>())
                output = native->output();
    m_pointer = zwlr_virtual_pointer_manager_v1_create_virtual_pointer_with_output(
        m_pointerManager, wayland()->seat(), output);
}

void VirtualInput::destroyPointer() {
    if (m_pointer)
        zwlr_virtual_pointer_v1_destroy(m_pointer);
    m_pointer = nullptr;
}

void VirtualInput::flush() {
    wl_display_flush(wayland()->display());
}

void VirtualInput::key(int code, bool pressed) {
    if (!m_keyboard)
        return;
    zwp_virtual_keyboard_v1_key(m_keyboard, time(), code, pressed ? WL_KEYBOARD_KEY_STATE_PRESSED : WL_KEYBOARD_KEY_STATE_RELEASED);
    // xkb numbers keys from 8.
    if (xkb_state_update_key(m_state, code + 8, pressed ? XKB_KEY_DOWN : XKB_KEY_UP))
        zwp_virtual_keyboard_v1_modifiers(m_keyboard,
            xkb_state_serialize_mods(m_state, XKB_STATE_MODS_DEPRESSED),
            xkb_state_serialize_mods(m_state, XKB_STATE_MODS_LATCHED),
            xkb_state_serialize_mods(m_state, XKB_STATE_MODS_LOCKED),
            xkb_state_serialize_layout(m_state, XKB_STATE_LAYOUT_EFFECTIVE));
    flush();
}

void VirtualInput::move(qreal dx, qreal dy) {
    // A stick near its dead zone moves less than can be sent, which would only show the cursor.
    if (wl_fixed_from_double(dx) || wl_fixed_from_double(dy))
        sendMove(dx, dy);
}

void VirtualInput::sendMove(qreal dx, qreal dy) {
    createPointer();
    if (!m_pointer)
        return;
    zwlr_virtual_pointer_v1_motion(m_pointer, time(), wl_fixed_from_double(dx), wl_fixed_from_double(dy));
    zwlr_virtual_pointer_v1_frame(m_pointer);
    flush();
}

void VirtualInput::button(int code, bool pressed) {
    createPointer();
    if (!m_pointer)
        return;
    // A mouse can have left the cursor on the other screen, and moving brings it back.
    if (pressed)
        sendMove(0, 0);
    zwlr_virtual_pointer_v1_button(m_pointer, time(), code, pressed ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED);
    zwlr_virtual_pointer_v1_frame(m_pointer);
    flush();
}

void VirtualInput::scroll(qreal dx, qreal dy) {
    createPointer();
    if (m_pointer)
        scroll(m_pointer, dx, dy);
}

void VirtualInput::scrollFocused(qreal dx, qreal dy) {
    // Our niri takes one that is for no screen to the window with the focus.
    if (!m_focusPointer && m_pointerManager)
        m_focusPointer = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(m_pointerManager, wayland()->seat());
    if (m_focusPointer)
        scroll(m_focusPointer, dx, dy);
}

void VirtualInput::scroll(zwlr_virtual_pointer_v1 *pointer, qreal dx, qreal dy) {
    if (dx)
        zwlr_virtual_pointer_v1_axis(pointer, time(), WL_POINTER_AXIS_HORIZONTAL_SCROLL, wl_fixed_from_double(dx));
    if (dy)
        zwlr_virtual_pointer_v1_axis(pointer, time(), WL_POINTER_AXIS_VERTICAL_SCROLL, wl_fixed_from_double(dy));
    // niri drops a source that comes before the movement. The trackpad glides by
    // itself, which programs would add to if this were called a finger.
    zwlr_virtual_pointer_v1_axis_source(pointer, WL_POINTER_AXIS_SOURCE_CONTINUOUS);
    zwlr_virtual_pointer_v1_frame(pointer);
    flush();
}
