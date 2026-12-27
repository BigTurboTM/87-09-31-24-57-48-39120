#pragma once

#include <QElapsedTimer>
#include <QHash>
#include <QObject>
#include <QPointF>
#include <QSet>
#include <QSocketNotifier>
#include <QTimer>
#include <QtQml/qqmlregistration.h>
#include <linux/input-event-codes.h>
#include <memory>

// Uses the desktop with the controller. The left stick and the triggers are a mouse,
// the right stick scrolls, and the buttons are keys or something for the shell to do.
//
// It leaves the controller alone while another program has it open, as games and
// emulators do. A browser opens it too when a page asks for it, so there it only
// stops for a full-screen page.
class Gamepad : public QObject {
    Q_OBJECT
    QML_ELEMENT
    // Whether the window in use is a browser that isn't full-screen.
    Q_PROPERTY(bool browsing MEMBER m_browsing WRITE setBrowsing NOTIFY browsingChanged)
    // Whether that window is a full-screen Android app. We can't see that it uses the controller.
    Q_PROPERTY(bool android MEMBER m_android WRITE setAndroid NOTIFY androidChanged)

public:
    explicit Gamepad(QObject *parent = nullptr) : Gamepad(QStringLiteral("/sys/class/input"), QStringLiteral("/dev"), parent) {}
    // For tests: where the devices are described, and where they are.
    Gamepad(const QString &sys, const QString &dev, QObject *parent = nullptr);
    ~Gamepad() override;

    void setBrowsing(bool browsing);
    void setAndroid(bool android);

signals:
    void browsingChanged();
    void androidChanged();
    // Linux codes of a key, and of a mouse button.
    void key(int code, bool pressed);
    void button(int code, bool pressed);
    // Down and to the right.
    void scrolled(qreal dx, qreal dy);
    void moved(qreal dx, qreal dy);
    // Something else that a button is for: "apps", "previous", "next", "overview",
    // "close", "home" or "back".
    void asked(const QString &what);

private:
    struct Range {
        int low = -32768, high = 32767;
    };
    struct Pad {
        ~Pad();
        int fd = -1;
        QSocketNotifier *notifier = nullptr;
        Range ranges[ABS_RZ + 1];
        // From -1 to 1.
        QPointF left, right;
        bool playStation = false;
        // The Home button is down, and nothing came of it yet.
        bool home = false;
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
    void update();
    void tick();
    User user() const;

    const QString m_sys, m_dev;
    bool m_browsing = false;
    bool m_android = false;
    int m_inotify = -1;
    std::unique_ptr<QSocketNotifier> m_changes;
    // The names in /dev of each controller, also those that we can't open yet.
    QHash<QString, QStringList> m_found;
    QHash<QString, std::shared_ptr<Pad>> m_pads;
    User m_user = User::Nobody;
    QSet<int> m_down;
    QTimer m_settle, m_ticks, m_hold;
    QElapsedTimer m_clock;
};
