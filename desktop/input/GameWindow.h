#pragma once

#include <QObject>
#include <QPointer>
#include <QQuickWindow>
#include <QTimer>
#include <QtQml/qqmlregistration.h>

// The window on the bottom screen in Game Mode. gamescope shows a game's window
// before others, and takes every X11 window for a game until it hears that it isn't one.
class GameWindow : public QObject {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(QQuickWindow *window READ window WRITE setWindow NOTIFY windowChanged)
    // Apps that use both screens get this one while they run, unless this is set.
    Q_PROPERTY(bool inFront MEMBER m_inFront WRITE setInFront NOTIFY inFrontChanged)
    // The screen that it is on, like DSI-1.
    Q_PROPERTY(QString screen MEMBER m_screen NOTIFY screenChanged)

public:
    explicit GameWindow(QObject *parent = nullptr);

    QQuickWindow *window() const { return m_window; }
    void setWindow(QQuickWindow *window);
    void setInFront(bool inFront);

    // Whether a screen shows something. One that isn't known counts as lit.
    Q_INVOKABLE bool isLit(const QString &screen) const;

signals:
    void windowChanged();
    void inFrontChanged();
    void screenChanged();

private:
    void takePlace();

    QPointer<QQuickWindow> m_window;
    bool m_inFront = false;
    QString m_screen;
    QTimer m_shown, m_light;
};
