#pragma once
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusVirtualObject>
#include <QQmlEngine>
#include <QStringList>
#include <QVariantMap>

class QDBusServiceWatcher;

// Programs ask the desktop portal for a file, a folder or a place to save, and the
// portal asks this. It keeps the questions, one after the other, until the shell has
// answered them: see deck/FilePicker.qml.
class FilePortal : public QDBusVirtualObject {
    Q_OBJECT
    QML_ELEMENT
    // Nothing, or the question that waits for an answer:
    //   id, kind ("open", "folder", "save" or "files"), several, app, folder, name,
    //   names, filters [{name, globs, types}], filter, and
    //   choices [{id, label, options [{id, label}], value}].
    Q_PROPERTY(QVariantMap request READ request NOTIFY requestChanged)
    // Whether the portal can find this.
    Q_PROPERTY(bool active READ active NOTIFY activeChanged)
public:
    explicit FilePortal(QObject *parent = nullptr);

    QVariantMap request() const;
    bool active() const { return m_active; }

    // Both answer the question with this number, and only while it waits.
    Q_INVOKABLE void answer(int id, const QStringList &paths, int filter = -1, const QVariantMap &choices = {});
    Q_INVOKABLE void cancel(int id);
    // On the session's bus, under our name.
    Q_INVOKABLE bool listen();

    QString introspect(const QString &path) const override;
    bool handleMessage(const QDBusMessage &message, const QDBusConnection &connection) override;

signals:
    void requestChanged();
    void activeChanged();

private:
    struct Question {
        QVariantMap about;
        // As the program sent them, to send the chosen one back.
        QVariantList filters;
        QString handle;
        QDBusMessage message;
        QDBusConnection connection;
    };
    void finish(int id, uint response, const QVariantMap &results);
    void remove(qsizetype at);

    QList<Question> m_questions;
    int m_last = 0;
    bool m_active = false;
    QDBusServiceWatcher *m_callers;
};
