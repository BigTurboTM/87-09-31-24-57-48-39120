#pragma once

#include <QHash>
#include <QPointF>
#include <QPointer>
#include <QWindow>
#include <qpa/qwindowsysteminterface_p.h>

// Gives each finger to the window it is on. Qt gives them all to the window that was touched
// first: while a thumb rests on the keyboard's trackpad, the other screen's windows don't notice
// taps, and when the thumb moves, Qt places it as if it were on the window touched last.
// Without a finger on a second window, nothing is changed.
class WindowTouches : public QWindowSystemEventHandler {
public:
    WindowTouches();
    bool sendEvent(QWindowSystemInterfacePrivate::WindowSystemEvent *event) override;

private:
    struct Finger {
        QPointer<QWindow> window;
        QPointF at;
    };
    QHash<int, Finger> m_fingers;
};
