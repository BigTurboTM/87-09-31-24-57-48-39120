#include "SystemKey.h"

#include <QDir>
#include <QFile>
#include <cerrno>
#include <fcntl.h>
#include <linux/input.h>
#include <sys/inotify.h>
#include <unistd.h>

struct SystemKey::Device {
    explicit Device(int fd) : fd(fd), notifier(new QSocketNotifier(fd, QSocketNotifier::Read)) {}
    ~Device() {
        // It may be what tells us right now that the keyboard is gone.
        notifier->setEnabled(false);
        notifier->deleteLater();
        close(fd);
    }
    Q_DISABLE_COPY(Device)

    const int fd;
    QSocketNotifier *const notifier;
};

SystemKey::SystemKey(QObject *parent) : QObject(parent) {
    // A new keyboard is ours to open a moment later. InputPlumber makes new ones
    // whenever the kind of controller changes.
    m_settle.setSingleShot(true);
    m_settle.setInterval(150);
    connect(&m_settle, &QTimer::timeout, this, &SystemKey::look);
    connect(this, &SystemKey::changed, &m_settle, qOverload<>(&QTimer::start));

    m_inotify = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (m_inotify < 0) {
        qWarning("Can't see new keyboards: %m");
        return;
    }
    inotify_add_watch(m_inotify, "/dev/input", IN_CREATE | IN_DELETE | IN_ATTRIB);
    m_changes = std::make_unique<QSocketNotifier>(m_inotify, QSocketNotifier::Read);
    connect(m_changes.get(), &QSocketNotifier::activated, this, [this] {
        alignas(inotify_event) char buffer[4096];
        while (::read(m_inotify, buffer, sizeof(buffer)) > 0) {}
        if (!m_settle.isActive())
            m_settle.start();
    });
}

SystemKey::~SystemKey() {
    m_changes.reset();
    if (m_inotify >= 0)
        close(m_inotify);
}

void SystemKey::look() {
    QHash<QString, std::shared_ptr<Device>> found;
    for (const QString &name : QDir("/sys/class/input").entryList({QStringLiteral("event*")})) {
        QFile file("/sys/class/input/" + name + "/device/name");
        if (!file.open(QFile::ReadOnly) || QString::fromUtf8(file.readAll().trimmed()) != m_keyboard)
            continue;
        auto device = m_devices.value(name);
        if (!device) {
            const int fd = open(QFile::encodeName("/dev/input/" + name).constData(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
            if (fd < 0)
                continue;
            device = std::make_shared<Device>(fd);
            connect(device->notifier, &QSocketNotifier::activated, this, [this, name] { read(name); });
        }
        found.insert(name, device);
    }
    m_devices = found;
}

void SystemKey::read(const QString &name) {
    const auto device = m_devices.value(name);
    if (!device)
        return;
    input_event events[64];
    const ssize_t size = ::read(device->fd, events, sizeof(events));
    if (size <= 0) {
        if (size < 0 && (errno == EAGAIN || errno == EINTR))
            return;
        // It is gone. Another one can have its name.
        m_devices.remove(name);
        if (!m_settle.isActive())
            m_settle.start();
        return;
    }
    for (size_t i = 0; i < size / sizeof(input_event); i++)
        if (events[i].type == EV_KEY && events[i].code == m_code && events[i].value == 1)
            emit pressed();
}
