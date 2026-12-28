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
constexpr qreal deadZone = 0.15;
// In pixels a second. The top screen is 480 high.
constexpr qreal fullSpeed = 1800;
// The mouse follows smaller moves, for small targets. The screen is 853 wide.
constexpr qreal mouseDeadZone = 0.1;
constexpr qreal mouseSpeed = 1000;
// A trigger clicks when it is this far down, and lets go here on its way up.
constexpr qreal triggerDown = 0.5;
constexpr qreal triggerUp = 0.3;
// How long Start is held to close a window.
constexpr int holdMs = 700;
// The top screen shows 120 pictures a second.
constexpr int tickMs = 8;
// Devices come and are opened in several steps.
constexpr int settleMs = 150;

// Half way is a quarter of the speed. A stick follows the tilt evenly, which is right for
// games, but here small moves are for small targets.
qreal ease(qreal beyond) {
    return beyond * beyond;
}

qreal speed(qreal stick) {
    const qreal beyond = (std::abs(stick) - deadZone) / (1 - deadZone);
    return beyond > 0 ? std::copysign(ease(std::min(beyond, 1.0)) * fullSpeed, stick) : 0;
}

QPointF scrollSpeed(const QPointF &stick) {
    return {speed(stick.x()), speed(stick.y())};
}

// The same in every direction, or it would snap to straight lines.
QPointF pointerSpeed(const QPointF &stick) {
    const qreal length = std::hypot(stick.x(), stick.y());
    const qreal beyond = (std::min(length, 1.0) - mouseDeadZone) / (1 - mouseDeadZone);
    return beyond > 0 ? stick / length * ease(beyond) * mouseSpeed : QPointF();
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
    m_hold.setSingleShot(true);
    m_hold.setInterval(holdMs);
    connect(&m_hold, &QTimer::timeout, this, [this] { emit asked(QStringLiteral("close")); });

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

void Gamepad::setBrowsing(bool browsing) {
    if (m_browsing == browsing)
        return;
    m_browsing = browsing;
    apply();
    emit browsingChanged();
}

void Gamepad::setAndroid(bool android) {
    if (m_android == android)
        return;
    m_android = android;
    apply();
    emit androidChanged();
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
    const bool active = !m_android && (m_user == User::Nobody || (m_user == User::Game && m_browsing));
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
    pad->ranges[ABS_Z] = pad->ranges[ABS_RZ] = {0, 255};
    for (int axis : {ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ}) {
        input_absinfo info = {};
        if (ioctl(fd, EVIOCGABS(axis), &info) == 0 && info.maximum > info.minimum)
            pad->ranges[axis] = {info.minimum, info.maximum};
    }
    input_id id = {};
    pad->playStation = ioctl(fd, EVIOCGID, &id) == 0 && id.vendor == 0x054c;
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
    update();
}

void Gamepad::handle(Pad &pad, int type, int code, int value) {
    if (type == EV_SYN && code == SYN_DROPPED) {
        // Something was lost, maybe that a button went up.
        pad.lost = true;
        pad.left = pad.right = {};
        pad.home = false;
        letGo();
    } else if (type == EV_SYN) {
        pad.lost = false;
    } else if (pad.lost) {
        return;
    } else if (type == EV_KEY) {
        // The kernel calls the upper button of an Xbox controller West, and the left one North.
        if (!pad.playStation && (code == BTN_NORTH || code == BTN_WEST))
            code = code == BTN_NORTH ? BTN_WEST : BTN_NORTH;
        switch (code) {
        case BTN_SOUTH:
            // For Back, which such a controller doesn't have, InputPlumber presses
            // Home and this one. Home comes first and goes up last.
            if (value && pad.home) {
                pad.home = false;
                emit asked(QStringLiteral("back"));
                return;
            }
            return press(KEY_ENTER, value);
        case BTN_MODE:
            // Until it goes up, it can still turn out to be Back.
            if (!value && pad.home)
                emit asked(QStringLiteral("home"));
            pad.home = value;
            return;
        case BTN_EAST: return press(KEY_ESC, value);
        case BTN_WEST: return press(KEY_TAB, value);
        case BTN_START: return value ? m_hold.start() : m_hold.stop();
        case BTN_DPAD_UP: return press(KEY_UP, value);
        case BTN_DPAD_DOWN: return press(KEY_DOWN, value);
        case BTN_DPAD_LEFT: return press(KEY_LEFT, value);
        case BTN_DPAD_RIGHT: return press(KEY_RIGHT, value);
        }
        if (value) {
            switch (code) {
            case BTN_NORTH: emit asked(QStringLiteral("apps")); return;
            case BTN_TL: emit asked(QStringLiteral("previous")); return;
            case BTN_TR: emit asked(QStringLiteral("next")); return;
            case BTN_SELECT: emit asked(QStringLiteral("overview")); return;
            }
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
    } else if (type == EV_ABS && code <= ABS_RZ) {
        const auto [low, high] = pad.ranges[code];
        const qreal part = qreal(value - low) / (high - low);
        switch (code) {
        case ABS_X: pad.left.setX(2 * part - 1); return;
        case ABS_Y: pad.left.setY(2 * part - 1); return;
        case ABS_RX: pad.right.setX(2 * part - 1); return;
        case ABS_RY: pad.right.setY(2 * part - 1); return;
        }
        const int click = code == ABS_RZ ? BTN_LEFT : BTN_RIGHT;
        if (part > triggerDown)
            press(click, true);
        else if (part < triggerUp)
            press(click, false);
    }
}

void Gamepad::press(int code, bool pressed) {
    if (pressed == m_down.contains(code))
        return;
    if (pressed)
        m_down.insert(code);
    else
        m_down.remove(code);
    if (code == BTN_LEFT || code == BTN_RIGHT)
        emit button(code, pressed);
    else
        emit key(code, pressed);
}

void Gamepad::letGo() {
    const auto down = m_down.values();
    for (int code : down)
        press(code, false);
    m_hold.stop();
    update();
}

// Only wakes up while a stick is moved.
void Gamepad::update() {
    bool moving = false;
    for (const auto &pad : std::as_const(m_pads))
        moving |= !scrollSpeed(pad->right).isNull() || !pointerSpeed(pad->left).isNull();
    if (moving == m_ticks.isActive())
        return;
    if (moving) {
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
    QPointF scroll, move;
    for (const auto &pad : std::as_const(m_pads)) {
        scroll += scrollSpeed(pad->right) * seconds;
        move += pointerSpeed(pad->left) * seconds;
    }
    if (!scroll.isNull())
        emit scrolled(scroll.x(), scroll.y());
    if (!move.isNull())
        emit moved(move.x(), move.y());
}
