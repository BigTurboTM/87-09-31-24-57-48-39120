#pragma once

#include <QHash>
#include <QObject>
#include <QSocketNotifier>
#include <QTimer>
#include <QtQml/qqmlregistration.h>
#include <memory>

// A key of one keyboard, wherever it is typed. For Game Mode, where Steam and the
// games have the keyboard.
class SystemKey : public QObject {
    Q_OBJECT
    QML_ELEMENT
    // The keyboard's name.
    Q_PROPERTY(QString keyboard MEMBER m_keyboard NOTIFY changed)
    // Linux code of the key.
    Q_PROPERTY(int code MEMBER m_code NOTIFY changed)

public:
    explicit SystemKey(QObject *parent = nullptr);
    ~SystemKey() override;

signals:
    void changed();
    void pressed();

private:
    struct Device;

    void look();
    void read(const QString &name);

    QString m_keyboard;
    int m_code = 0;
    int m_inotify = -1;
    std::unique_ptr<QSocketNotifier> m_changes;
    QHash<QString, std::shared_ptr<Device>> m_devices;
    QTimer m_settle;
};
