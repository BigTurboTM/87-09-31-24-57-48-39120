#include "GameWindow.h"

#include <QCursor>
#include <QDir>
#include <QFile>
#include <QGuiApplication>
#include <cstdlib>
#include <xcb/xcb.h>

GameWindow::GameWindow(QObject *parent) : QObject(parent) {
    m_shown.setSingleShot(true);
    m_shown.setInterval(2000);
    connect(&m_shown, &QTimer::timeout, this, &GameWindow::takePlace);
    // gamescope tries once to light the screen, which can fail while the top one
    // changes too. It tries again with the next picture, and ours stands still.
    m_light.setInterval(1000);
    connect(&m_light, &QTimer::timeout, this, [this] {
        if (m_window && !isLit(m_screen))
            m_window->update();
    });
}

void GameWindow::setWindow(QQuickWindow *window) {
    if (m_window == window)
        return;
    if (m_window)
        disconnect(m_window, nullptr, this, nullptr);
    m_window = window;
    if (window) {
        window->setCursor(Qt::BlankCursor);
        // gamescope only listens once it knows the window, which it has when it makes it active.
        connect(window, &QWindow::activeChanged, this, &GameWindow::takePlace);
        const auto shown = [this](bool visible) {
            if (visible) {
                m_shown.start();
                m_light.start();
            } else {
                m_shown.stop();
                m_light.stop();
            }
        };
        connect(window, &QWindow::visibleChanged, this, shown);
        shown(window->isVisible());
    }
    emit windowChanged();
}

void GameWindow::setInFront(bool inFront) {
    if (m_inFront == inFront)
        return;
    m_inFront = inFront;
    takePlace();
    emit inFrontChanged();
}

void GameWindow::takePlace() {
    const auto *x11 = qGuiApp->nativeInterface<QNativeInterface::QX11Application>();
    if (!x11 || !m_window || !m_window->isVisible())
        return;
    auto *connection = x11->connection();
    const char name[] = "STEAM_GAME";
    auto *reply = xcb_intern_atom_reply(connection, xcb_intern_atom(connection, 0, sizeof name - 1, name), nullptr);
    if (!reply)
        return;
    // Any number makes it a game.
    const uint32_t game = m_inFront;
    xcb_change_property(connection, XCB_PROP_MODE_REPLACE, xcb_window_t(m_window->winId()), reply->atom,
                        XCB_ATOM_CARDINAL, 32, 1, &game);
    xcb_flush(connection);
    std::free(reply);
}

bool GameWindow::isLit(const QString &screen) const {
    const QDir screens(qEnvironmentVariable("THOR_SCREENS", "/sys/class/drm"));
    if (screen.isEmpty())
        return true;
    for (const QString &name : screens.entryList({"card*-" + screen}, QDir::Dirs)) {
        QFile enabled(screens.filePath(name + "/enabled"));
        if (enabled.open(QFile::ReadOnly))
            return enabled.readAll().trimmed() == "enabled";
    }
    return true;
}
