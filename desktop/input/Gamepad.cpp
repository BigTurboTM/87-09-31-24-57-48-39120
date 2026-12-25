#include "Gamepad.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <cmath>
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <string>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {

// How far the stick moves before the page does, so that it doesn't drift, and
// scrolls straight when it isn't pushed quite straight.
constexpr qreal deadZone = 0.2;
// In pixels a second. The top screen is 480 high.
constexpr qreal fullSpeed = 1800;
// The top screen shows 120 pictures a second.
constexpr int tickMs = 8;
// Devices come and are opened in several steps.
constexpr int settleMs = 150;

qreal speed(qreal stick) {
    const qreal beyond = (std::abs(stick) - deadZone) / (1 - deadZone);
    return beyond > 0 ? std::copysign(std::min(beyond, 1.0) * fullSpeed, stick) : 0;
}

// The kernel lists what a device has as words of 64 bits, the highest first.
bool has(const QString &capabilities, int code) {
    QFile file(capabilities);
    if (!file.open(QIODevice::ReadOnly))
        return false;
    const QList<QByteArray> words = file.readAll().simplified().split(' ');
    const int word = words.size() - 1 - code / 64;
    return word >= 0 && words[word].toULongLong(nullptr, 16) >> (code % 64) & 1;
}

struct Directory {
    explicit Directory(const char *path) : dir(opendir(path)) {}
    ~Directory() {
        if (dir)
            closedir(dir);
    }
    Q_DISABLE_COPY(Directory)
    const dirent *next() const { return dir ? readdir(dir) : nullptr; }

    DIR *const dir;
};

QString linkTarget(const std::string &path) {
    char target[1024];
    const ssize_t size = readlink(path.c_str(), target, sizeof(target));
    return size > 0 ? QString::fromLocal8Bit(target, size) : QString();
}

} // namespace

Gamepad::Pad::~Pad() {
    // It may be what tells us right now that the controller is gone.
    notifier->setEnabled(false);
    notifier->deleteLater();
    close(fd);
}

Gamepad::Gamepad(const QString &sys, const QString &dev, QObject *parent) : QObject(parent), m_sys(sys), m_dev(dev) {
    m_settle.setSingleShot(true);
    m_settle.setInterval(settleMs);
    connect(&m_settle, &QTimer::timeout, this, &Gamepad::look);
    m_ticks.setTimerType(Qt::PreciseTimer);
    m_ticks.setInterval(tickMs);
    connect(&m_ticks, &QTimer::timeout, this, &Gamepad::tick);

    m_inotify = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (m_inotify < 0) {
        qWarning("Can't see when controllers are used: %m");
        return;
    }
    m_changes = std::make_unique<QSocketNotifier>(m_inotify, QSocketNotifier::Read);
    connect(m_changes.get(), &QSocketNotifier::activated, this, &Gamepad::changed);
    inotify_add_watch(m_inotify, QFile::encodeName(m_dev + "/input").constData(), IN_CREATE | IN_DELETE);
    look();
}

Gamepad::~Gamepad() {
    m_changes.reset();
    if (m_inotify >= 0)
        close(m_inotify);
}

void Gamepad::setEnabled(bool enabled) {
    if (m_enabled == enabled)
        return;
    m_enabled = enabled;
    apply();
    emit enabledChanged();
}

void Gamepad::setBrowsing(bool browsing) {
    if (m_browsing == browsing)
        return;
    m_browsing = browsing;
    apply();
    emit browsingChanged();
}

void Gamepad::changed() {
    alignas(inotify_event) char buffer[4096];
    while (::read(m_inotify, buffer, sizeof(buffer)) > 0) {}
    // Not again for each change, or it could be put off forever.
    if (!m_settle.isActive())
        m_settle.start();
}

void Gamepad::watch(const QString &path) {
    // The same file again only sets the same watch again. It goes with the file.
    inotify_add_watch(m_inotify, QFile::encodeName(path).constData(), IN_OPEN | IN_CLOSE | IN_ATTRIB);
}

// Looks for controllers, and for who uses them.
void Gamepad::look() {
    QHash<QString, QStringList> found;
    for (const QString &name : QDir(m_sys).entryList({QStringLiteral("event*")})) {
        const QString device = m_sys + '/' + name + "/device";
        // Only what InputPlumber made. It keeps the real ones for itself.
        if (!QFileInfo(device).canonicalFilePath().contains(QLatin1String("/devices/virtual/")))
            continue;
        if (!has(device + "/capabilities/key", BTN_SOUTH) || !has(device + "/capabilities/abs", ABS_RX))
            continue;
        // Programs can also use it as an old joystick, or read a PlayStation one directly.
        QStringList files{"input/" + name};
        for (const QString &joystick : QDir(device).entryList({QStringLiteral("js*")}))
            files.append("input/" + joystick);
        files.append(QDir(device + "/device/hidraw").entryList({QStringLiteral("hidraw*")}));
        for (const QString &file : files)
            watch(m_dev + '/' + file);
        found.insert(name, files);
    }
    m_found = found;
    m_user = user();
    apply();
}

Gamepad::User Gamepad::user() const {
    QSet<QString> names;
    for (const QStringList &files : m_found)
        for (const QString &file : files)
            names.insert(file.section('/', -1));
    if (names.isEmpty())
        return User::Nobody;

    User result = User::Nobody;
    const std::string own = std::to_string(getpid());
    const Directory processes("/proc");
    while (const dirent *process = processes.next()) {
        struct stat info;
        if (!isdigit(process->d_name[0]) || process->d_name == own ||
            fstatat(dirfd(processes.dir), process->d_name, &info, 0) || info.st_uid != getuid())
            continue;
        const std::string path = std::string("/proc/") + process->d_name;
        const Directory files((path + "/fd").c_str());
        while (const dirent *file = files.next()) {
            // Only the name, as looking at the file itself can hang. The path can
            // differ in a Flatpak, but not what comes last.
            if (!names.contains(linkTarget(path + "/fd/" + file->d_name).section('/', -1)))
                continue;
            if (linkTarget(path + "/exe").endsWith(QLatin1String("/steam")))
                return User::Steam;
            result = User::Game;
            break;
        }
    }
    return result;
}

// Opens the controllers, or closes them so that a game doesn't wake us up.
void Gamepad::apply() {
    // Steam has its own controls for the desktop.
    const bool active = m_enabled && (m_user == User::Nobody || (m_user == User::Game && m_browsing));
    if (!active) {
        m_pads.clear();
        letGo();
        return;
    }
    const auto known = m_pads.keys();
    for (const QString &name : known) {
        if (!m_found.contains(name)) {
            m_pads.remove(name);
            letGo();
        }
    }
    for (auto it = m_found.cbegin(); it != m_found.cend(); ++it)
        if (!m_pads.contains(it.key()))
            open(it.key());
}

void Gamepad::open(const QString &name) {
    const int fd = ::open(QFile::encodeName(m_dev + "/input/" + name).constData(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    // udev lets us open a new one a moment later, which is a change too.
    if (fd < 0)
        return;
    auto pad = std::make_shared<Pad>();
    pad->fd = fd;
    for (int axis : {0, 1}) {
        input_absinfo info = {};
        if (ioctl(fd, EVIOCGABS(axis ? ABS_RY : ABS_RX), &info) == 0 && info.maximum > info.minimum)
            pad->ranges[axis] = {info.minimum, info.maximum};
    }
    pad->notifier = new QSocketNotifier(fd, QSocketNotifier::Read);
    connect(pad->notifier, &QSocketNotifier::activated, this, [this, name] { read(name); });
    m_pads.insert(name, pad);
}

void Gamepad::read(const QString &name) {
    // What it leads to can close the controller.
    const std::shared_ptr<Pad> pad = m_pads.value(name);
    if (!pad)
        return;
    input_event events[64];
    const ssize_t size = ::read(pad->fd, events, sizeof(events));
    if (size <= 0) {
        if (size < 0 && (errno == EAGAIN || errno == EINTR))
            return;
        // It is gone.
        m_pads.remove(name);
        letGo();
        return;
    }
    for (size_t i = 0; i < size / sizeof(input_event) && m_pads.value(name) == pad; i++)
        handle(*pad, events[i].type, events[i].code, events[i].value);
    moved();
}

void Gamepad::handle(Pad &pad, int type, int code, int value) {
    if (type == EV_SYN && code == SYN_DROPPED) {
        // Something was lost, maybe that a button went up.
        pad.lost = true;
        pad.stick[0] = pad.stick[1] = 0;
        letGo();
    } else if (type == EV_SYN) {
        pad.lost = false;
    } else if (pad.lost) {
        return;
    } else if (type == EV_KEY) {
        switch (code) {
        case BTN_SOUTH: return press(KEY_ENTER, value);
        case BTN_DPAD_UP: return press(KEY_UP, value);
        case BTN_DPAD_DOWN: return press(KEY_DOWN, value);
        case BTN_DPAD_LEFT: return press(KEY_LEFT, value);
        case BTN_DPAD_RIGHT: return press(KEY_RIGHT, value);
        }
    } else if (type == EV_ABS && (code == ABS_HAT0X || code == ABS_HAT0Y)) {
        const bool sideways = code == ABS_HAT0X;
        // The one that goes up first.
        if (value >= 0)
            press(sideways ? KEY_LEFT : KEY_UP, false);
        if (value <= 0)
            press(sideways ? KEY_RIGHT : KEY_DOWN, false);
        if (value)
            press(sideways ? (value < 0 ? KEY_LEFT : KEY_RIGHT) : (value < 0 ? KEY_UP : KEY_DOWN), true);
    } else if (type == EV_ABS && (code == ABS_RX || code == ABS_RY)) {
        const int axis = code == ABS_RY;
        const auto [low, high] = pad.ranges[axis];
        pad.stick[axis] = (2.0 * value - low - high) / (high - low);
    }
}

void Gamepad::press(int code, bool pressed) {
    if (pressed == m_down.contains(code))
        return;
    if (pressed)
        m_down.insert(code);
    else
        m_down.remove(code);
    emit key(code, pressed);
}

void Gamepad::letGo() {
    const auto down = m_down.values();
    for (int code : down)
        press(code, false);
    moved();
}

void Gamepad::moved() {
    bool scrolling = false;
    for (const auto &pad : std::as_const(m_pads))
        scrolling |= speed(pad->stick[0]) || speed(pad->stick[1]);
    if (scrolling == m_ticks.isActive())
        return;
    if (scrolling) {
        m_clock.start();
        m_ticks.start();
    } else {
        m_ticks.stop();
    }
}

void Gamepad::tick() {
    // After a pause, go on from here instead of jumping.
    const qreal seconds = std::min(m_clock.nsecsElapsed() / 1e9, 0.05);
    m_clock.start();
    qreal dx = 0, dy = 0;
    for (const auto &pad : std::as_const(m_pads)) {
        dx += speed(pad->stick[0]) * seconds;
        dy += speed(pad->stick[1]) * seconds;
    }
    emit scrolled(dx, dy);
}
