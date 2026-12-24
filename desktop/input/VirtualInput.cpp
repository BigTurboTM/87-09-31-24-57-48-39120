#include "VirtualInput.h"

#include <QGuiApplication>
#include <QScreen>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>

#include "virtual-keyboard-unstable-v1.h"
#include "wlr-virtual-pointer-unstable-v1.h"

namespace {

QNativeInterface::QWaylandApplication *wayland() {
    return qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
}

struct Managers {
    zwp_virtual_keyboard_manager_v1 *keyboard = nullptr;
    zwlr_virtual_pointer_manager_v1 *pointer = nullptr;
};

const wl_registry_listener registryListener = {
    .global = [](void *data, wl_registry *registry, uint32_t name, const char *interface, uint32_t version) {
        auto *managers = static_cast<Managers *>(data);
        if (!strcmp(interface, zwp_virtual_keyboard_manager_v1_interface.name))
            managers->keyboard = static_cast<zwp_virtual_keyboard_manager_v1 *>(
                wl_registry_bind(registry, name, &zwp_virtual_keyboard_manager_v1_interface, 1));
        else if (!strcmp(interface, zwlr_virtual_pointer_manager_v1_interface.name) && version >= 2)
            managers->pointer = static_cast<zwlr_virtual_pointer_manager_v1 *>(
                wl_registry_bind(registry, name, &zwlr_virtual_pointer_manager_v1_interface, 2));
    },
    .global_remove = [](void *, wl_registry *, uint32_t) {},
};

} // namespace

VirtualInput::VirtualInput(QObject *parent) : QObject(parent) {
    m_clock.start();
    auto *app = wayland();
    if (!app)
        return;

    // Qt reads the connection too, so ask for the globals on a queue of our own.
    wl_display *display = app->display();
    wl_event_queue *queue = wl_display_create_queue(display);
    auto *wrapped = static_cast<wl_display *>(wl_proxy_create_wrapper(display));
    wl_proxy_set_queue(reinterpret_cast<wl_proxy *>(wrapped), queue);
    wl_registry *registry = wl_display_get_registry(wrapped);
    wl_proxy_wrapper_destroy(wrapped);
    Managers managers;
    wl_registry_add_listener(registry, &registryListener, &managers);
    wl_display_roundtrip_queue(display, queue);
    wl_registry_destroy(registry);

    // Neither sends events, so they don't need the queue any more.
    m_keyboardManager = managers.keyboard;
    m_pointerManager = managers.pointer;
    for (void *proxy : {static_cast<void *>(m_keyboardManager), static_cast<void *>(m_pointerManager)})
        if (proxy)
            wl_proxy_set_queue(static_cast<wl_proxy *>(proxy), nullptr);
    wl_event_queue_destroy(queue);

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
    zwlr_virtual_pointer_v1_button(m_pointer, time(), code, pressed ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED);
    zwlr_virtual_pointer_v1_frame(m_pointer);
    flush();
}

void VirtualInput::scroll(qreal dx, qreal dy) {
    createPointer();
    if (!m_pointer)
        return;
    if (dx)
        zwlr_virtual_pointer_v1_axis(m_pointer, time(), WL_POINTER_AXIS_HORIZONTAL_SCROLL, wl_fixed_from_double(dx));
    if (dy)
        zwlr_virtual_pointer_v1_axis(m_pointer, time(), WL_POINTER_AXIS_VERTICAL_SCROLL, wl_fixed_from_double(dy));
    // niri drops a source that comes before the movement.
    zwlr_virtual_pointer_v1_axis_source(m_pointer, WL_POINTER_AXIS_SOURCE_FINGER);
    zwlr_virtual_pointer_v1_frame(m_pointer);
    flush();
}

void VirtualInput::endScroll() {
    if (!m_pointer)
        return;
    zwlr_virtual_pointer_v1_axis_stop(m_pointer, time(), WL_POINTER_AXIS_HORIZONTAL_SCROLL);
    zwlr_virtual_pointer_v1_axis_stop(m_pointer, time(), WL_POINTER_AXIS_VERTICAL_SCROLL);
    zwlr_virtual_pointer_v1_axis_source(m_pointer, WL_POINTER_AXIS_SOURCE_FINGER);
    zwlr_virtual_pointer_v1_frame(m_pointer);
    flush();
}
