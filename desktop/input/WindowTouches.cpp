#include "WindowTouches.h"

#include <QGuiApplication>
#include <private/qeventpoint_p.h>

using Interface = QWindowSystemInterfacePrivate;

WindowTouches::WindowTouches() { Interface::installWindowSystemEventHandler(this); }

bool WindowTouches::sendEvent(Interface::WindowSystemEvent *event) {
    if (event->type != Interface::Touch)
        return QWindowSystemEventHandler::sendEvent(event);
    auto *touch = static_cast<Interface::TouchEvent *>(event);
    if (touch->touchType == QEvent::TouchCancel) {
        m_fingers.clear();
        return QWindowSystemEventHandler::sendEvent(event);
    }

    // The window touched last. Every position is told as if it were on that one.
    QWindow *const last = touch->window;
    QList<std::pair<QWindow *, QList<QEventPoint>>> parts;
    for (QEventPoint point : std::as_const(touch->points)) {
        const auto state = point.state();
        if (state == QEventPoint::Pressed)
            m_fingers[point.id()] = {last, point.globalPosition()};
        const auto finger = m_fingers.find(point.id());
        QWindow *window = last;
        if (finger != m_fingers.end()) {
            window = finger->window;
            // Without a last window, as after it closed, where the finger went is unknown.
            if (state == QEventPoint::Updated && window && last)
                finger->at = window == last ? point.globalPosition()
                                            : window->mapToGlobal(last->mapFromGlobal(point.globalPosition()));
            QMutableEventPoint::detach(point);
            QMutableEventPoint::setGlobalPosition(point, finger->at);
            if (state == QEventPoint::Released)
                m_fingers.erase(finger);
        }
        auto part = std::find_if(parts.begin(), parts.end(), [&](const auto &p) { return p.first == window; });
        if (part == parts.end())
            part = parts.insert(parts.end(), {window, {}});
        part->second.append(point);
    }

    bool accepted = false;
    for (const auto &[window, points] : std::as_const(parts)) {
        QEventPoint::States states;
        for (const QEventPoint &point : points)
            states |= point.state();
        if (parts.size() > 1 && states == QEventPoint::Stationary)
            continue;
        const auto type = states == QEventPoint::Pressed ? QEvent::TouchBegin
            : states == QEventPoint::Released ? QEvent::TouchEnd : QEvent::TouchUpdate;
        Interface::TouchEvent own(window, touch->timestamp, type, static_cast<const QPointingDevice *>(touch->device),
                                  points, touch->modifiers);
        own.flags = touch->flags;
        QWindowSystemEventHandler::sendEvent(&own);
        accepted = accepted || own.eventAccepted;
    }
    event->eventAccepted = accepted;
    return true;
}

// Qt on Wayland only. It runs when this library is loaded, at the start of the shell.
static void start() {
    if (QGuiApplication::platformName().startsWith("wayland"))
        static WindowTouches touches;
}
Q_COREAPP_STARTUP_FUNCTION(start)
