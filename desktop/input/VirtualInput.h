#pragma once

#include <QElapsedTimer>
#include <QObject>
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
class VirtualInput : public QObject {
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

    Q_INVOKABLE void key(int code, bool pressed);
    Q_INVOKABLE void move(qreal dx, qreal dy);
    Q_INVOKABLE void button(int code, bool pressed);
    Q_INVOKABLE void scroll(qreal dx, qreal dy);
    Q_INVOKABLE void endScroll();

signals:
    void screenChanged();

private:
    uint32_t time() const { return static_cast<uint32_t>(m_clock.elapsed()); }
    bool createKeyboard();
    void createPointer();
    void destroyPointer();
    void flush();

    QString m_screen;
    QElapsedTimer m_clock;
    xkb_context *m_xkb = nullptr;
    xkb_state *m_state = nullptr;
    zwp_virtual_keyboard_manager_v1 *m_keyboardManager = nullptr;
    zwp_virtual_keyboard_v1 *m_keyboard = nullptr;
    zwlr_virtual_pointer_manager_v1 *m_pointerManager = nullptr;
    zwlr_virtual_pointer_v1 *m_pointer = nullptr;
};
