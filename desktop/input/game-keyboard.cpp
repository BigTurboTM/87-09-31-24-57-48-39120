// Shows the keyboard and trackpad on the whole screen, in Game Mode.
// /usr/libexec/thor/bottom-keyboard starts it.

#include <QDebug>
#include <QGuiApplication>
#include <QQmlEngine>
#include <QQuickView>
#include <QScreen>
#include <QTimer>
#include <xcb/xcb.h>

#include <cstdlib>

// Apps that use both screens get this one while they run. gamescope shows a game's window before
// others, and takes every X11 window for a game until it hears that it isn't one.
static void giveWay(const QWindow &window) {
    const auto *x11 = qGuiApp->nativeInterface<QNativeInterface::QX11Application>();
    if (!x11)
        return;
    auto *connection = x11->connection();
    const char name[] = "STEAM_GAME";
    auto *reply = xcb_intern_atom_reply(connection, xcb_intern_atom(connection, 0, sizeof name - 1, name), nullptr);
    if (!reply)
        return;
    const uint32_t noGame = 0;
    xcb_change_property(connection, XCB_PROP_MODE_REPLACE, xcb_window_t(window.winId()), reply->atom,
                        XCB_ATOM_CARDINAL, 32, 1, &noGame);
    xcb_flush(connection);
    std::free(reply);
}

int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    QGuiApplication::setApplicationName("thor-game-keyboard");
    QGuiApplication::setApplicationDisplayName("Keyboard");

    QQuickView view;
    // Right after logging in, we may not be allowed to add a keyboard yet. systemd tries again.
    const auto *input = view.engine()->singletonInstance<QObject *>("Thor.Input", "KernelInput");
    if (!input || !input->property("available").toBool())
        return 1;
    view.setColor(Qt::black);
    view.setCursor(Qt::BlankCursor);
    view.setResizeMode(QQuickView::SizeRootObjectToView);
    view.loadFromModule("Thor.Input", "GameKeyboard");
    if (view.status() != QQuickView::Ready) {
        qCritical() << "Can't show the keyboard:" << view.errors();
        return 1;
    }
    // gamescope does this too, but a little later.
    view.setGeometry(view.screen()->geometry());
    view.showFullScreen();
    // gamescope only listens once it knows the window, which it has when it makes it active.
    QObject::connect(&view, &QWindow::activeChanged, &view, [&view] { giveWay(view); });
    QTimer::singleShot(2000, &view, [&view] { giveWay(view); });
    return app.exec();
}
