#pragma once

#include <QByteArray>
#include <QObject>
#include <QSet>
#include <QTimer>
#include <memory>

struct zwp_input_method_manager_v2;
struct zwp_input_method_v2;

// What the program with the focus says about its text field.
//
// The compositor tells this to one on-screen keyboard only, so all of ours share it.
class TextField : public QObject {
    Q_OBJECT

public:
    static std::shared_ptr<TextField> shared();
    TextField();
    ~TextField() override;

    // It listens for as long as anyone wants it to.
    void setWatching(const QObject *who, bool watching);
    bool isActive() const { return m_current.active; }
    // False if there is no text field, or the program doesn't tell.
    bool isKnown() const { return m_current.active && !m_current.before.isEmpty(); }
    // The text up to the cursor.
    QByteArray before() const { return m_current.before; }
    // A password or the like.
    bool isSecret() const { return m_current.active && m_current.secret; }

signals:
    // The cursor may be in another field now.
    void entered();

private:
    struct State {
        bool active = false, secret = false;
        QByteArray before;
    };
    struct Listener;

    void start();
    void stop();

    zwp_input_method_manager_v2 *m_manager = nullptr;
    zwp_input_method_v2 *m_method = nullptr;
    QTimer m_retry;
    QSet<const QObject *> m_watching;
    bool m_isNew = false;
    // Changes count from the next "done" on.
    State m_pending, m_current;
};
