#pragma once

#include <QElapsedTimer>
#include <QHash>
#include <QObject>
#include <QSet>
#include <QSocketNotifier>
#include <QTimer>
#include <QtQml/qqmlregistration.h>
#include <memory>

// Uses the desktop with the controller: the right stick scrolls, the d-pad is
// the arrow keys, and the lower face button is Enter.
//
// It leaves the controller alone while another program has it open, as games and
// emulators do. A browser opens it too when a page asks for it, so there it only
// stops for a full-screen page.
class Gamepad : public QObject {
    Q_OBJECT
    QML_ELEMENT
    // Whether a window has the focus. The controller only works on windows.
    Q_PROPERTY(bool enabled MEMBER m_enabled WRITE setEnabled NOTIFY enabledChanged)
    // Whether that is a browser that isn't full-screen.
    Q_PROPERTY(bool browsing MEMBER m_browsing WRITE setBrowsing NOTIFY browsingChanged)

public:
    explicit Gamepad(QObject *parent = nullptr) : Gamepad(QStringLiteral("/sys/class/input"), QStringLiteral("/dev"), parent) {}
    // For tests: where the devices are described, and where they are.
    Gamepad(const QString &sys, const QString &dev, QObject *parent = nullptr);
    ~Gamepad() override;

    void setEnabled(bool enabled);
    void setBrowsing(bool browsing);

signals:
    void enabledChanged();
    void browsingChanged();
    // A Linux key code.
    void key(int code, bool pressed);
    // Down and to the right.
    void scrolled(qreal dx, qreal dy);

private:
    struct Range {
        int low = -32768, high = 32767;
    };
    struct Pad {
        ~Pad();
        int fd = -1;
        QSocketNotifier *notifier = nullptr;
        Range ranges[2];
        // Of the right stick, from -1 to 1.
        qreal stick[2] = {0, 0};
        bool lost = false;
    };
    enum class User { Nobody, Game, Steam };

    void look();
    void watch(const QString &path);
    void changed();
    void apply();
    void open(const QString &name);
    void read(const QString &name);
    void handle(Pad &pad, int type, int code, int value);
    void press(int code, bool pressed);
    void letGo();
    void moved();
    void tick();
    User user() const;

    const QString m_sys, m_dev;
    bool m_enabled = false;
    bool m_browsing = false;
    int m_inotify = -1;
    std::unique_ptr<QSocketNotifier> m_changes;
    // The names in /dev of each controller, also those that we can't open yet.
    QHash<QString, QStringList> m_found;
    QHash<QString, std::shared_ptr<Pad>> m_pads;
    User m_user = User::Nobody;
    QSet<int> m_down;
    QTimer m_settle, m_ticks;
    QElapsedTimer m_clock;
};
