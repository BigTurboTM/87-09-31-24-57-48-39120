// Shows the keyboard and trackpad on the whole screen, in Game Mode.
// /usr/libexec/thor/bottom-keyboard starts it.

#include <QDebug>
#include <QGuiApplication>
#include <QQmlEngine>
#include <QQuickView>
#include <QScreen>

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
    return app.exec();
}
