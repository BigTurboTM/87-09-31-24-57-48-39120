#pragma once

#include "InputSink.h"

#include <QElapsedTimer>
#include <QString>
#include <QtQml/qqmlregistration.h>
#include <xkbcommon/xkbcommon.h>

struct wl_event_queue;
struct wl_output;
struct zwlr_virtual_pointer_manager_v1;
struct zwlr_virtual_pointer_v1;
struct zwp_virtual_keyboard_manager_v1;
struct zwp_virtual_keyboard_v1;

// A keyboard and a mouse for the compositor, played by the bottom screen.
//
// Keys are Linux key codes on a US layout, whatever layout the desktop uses, so
// that each key types what is written on it.
class VirtualInput : public InputSink {
    Q_OBJECT
    QML_ELEMENT
    QML_SINGLETON
    // The screen that the pointer stays on.
    Q_PROPERTY(QString screen READ screen WRITE setScreen NOTIFY screenChanged)
    // False if the compositor doesn't allow it.
    Q_PROPERTY(bool available READ available CONSTANT)

public:
    explicit VirtualInput(QObject *parent = nullptr);
    ~VirtualInput() override;

    QString screen() const { return m_screen; }
    void setScreen(const QString &screen);
    bool available() const { return m_keyboard && m_pointerManager; }

    void key(int code, bool pressed) override;
    void move(qreal dx, qreal dy) override;
    void button(int code, bool pressed) override;
    void scroll(qreal dx, qreal dy) override;
    // Scrolls the window with the focus, wherever the mouse is.
    Q_INVOKABLE void scrollFocused(qreal dx, qreal dy);

signals:
    void screenChanged();

private:
    uint32_t time() const { return static_cast<uint32_t>(m_clock.elapsed()); }
    bool createKeyboard();
    void createPointer();
    void destroyPointer();
    void sendMove(qreal dx, qreal dy);
    void scroll(zwlr_virtual_pointer_v1 *pointer, qreal dx, qreal dy);
    void flush();

    QString m_screen;
    QElapsedTimer m_clock;
    xkb_context *m_xkb = nullptr;
    xkb_state *m_state = nullptr;
    zwp_virtual_keyboard_manager_v1 *m_keyboardManager = nullptr;
    zwp_virtual_keyboard_v1 *m_keyboard = nullptr;
    zwlr_virtual_pointer_manager_v1 *m_pointerManager = nullptr;
    zwlr_virtual_pointer_v1 *m_pointer = nullptr;
    zwlr_virtual_pointer_v1 *m_focusPointer = nullptr;
};
