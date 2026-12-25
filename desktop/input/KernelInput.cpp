#include "KernelInput.h"

#include <QtGlobal>
#include <cmath>
#include <cstdio>
#include <fcntl.h>
#include <initializer_list>
#include <linux/uinput.h>
#include <sys/ioctl.h>
#include <unistd.h>

namespace {

// A program that reads the keyboard has room for 64 events and loses the rest.
// A corrected word can be more than that at once, so give it time to read.
constexpr int burstKeys = 8, burstMs = 2;

int openDevice() {
    const int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        qWarning("Can't open /dev/uinput: %m");
    return fd;
}

int create(int fd, const char *name, unsigned short product) {
    if (fd < 0)
        return -1;
    uinput_setup setup = {};
    setup.id = {.bustype = BUS_VIRTUAL, .vendor = 0x7468, .product = product, .version = 1};
    snprintf(setup.name, sizeof(setup.name), "%s", name);
    if (ioctl(fd, UI_DEV_SETUP, &setup) == 0 && ioctl(fd, UI_DEV_CREATE) == 0)
        return fd;
    qWarning("Can't create the %s: %m", name);
    close(fd);
    return -1;
}

int createKeyboard() {
    const int fd = openDevice();
    if (fd >= 0) {
        ioctl(fd, UI_SET_EVBIT, EV_KEY);
        // The keys of a normal keyboard, as udev looks for many of them to know that it is one.
        for (int code = KEY_ESC; code <= KEY_COMPOSE; code++)
            ioctl(fd, UI_SET_KEYBIT, code);
    }
    return create(fd, "Bottom screen keyboard", 1);
}

int createMouse() {
    const int fd = openDevice();
    if (fd >= 0) {
        ioctl(fd, UI_SET_EVBIT, EV_KEY);
        for (int code : {BTN_LEFT, BTN_RIGHT, BTN_MIDDLE})
            ioctl(fd, UI_SET_KEYBIT, code);
        ioctl(fd, UI_SET_EVBIT, EV_REL);
        for (int code : {REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES})
            ioctl(fd, UI_SET_RELBIT, code);
    }
    return create(fd, "Bottom screen trackpad", 2);
}

// Sends what happened at one moment. Zeros are nothing.
void send(int fd, std::initializer_list<input_event> events) {
    input_event moment[8] = {};
    int count = 0;
    for (const input_event &event : events)
        if (event.type != EV_REL || event.value)
            moment[count++] = event;
    if (!count)
        return;
    moment[count++] = {.type = EV_SYN, .code = SYN_REPORT};
    const ssize_t size = count * sizeof(input_event);
    if (write(fd, moment, size) != size)
        qWarning("Input was lost: %m");
}

input_event happened(int type, int code, int value) {
    return {.type = static_cast<__u16>(type), .code = static_cast<__u16>(code), .value = value};
}

} // namespace

KernelInput::KernelInput(QObject *parent) : InputSink(parent), m_keyboard(createKeyboard()), m_mouse(createMouse()) {
    m_sinceBurst.start();
}

KernelInput::~KernelInput() {
    for (int fd : {m_keyboard, m_mouse})
        if (fd >= 0)
            close(fd);
}

int KernelInput::Steps::take(qreal distance) {
    rest += distance;
    const qreal whole = std::trunc(rest);
    rest -= whole;
    return static_cast<int>(whole);
}

void KernelInput::key(int code, bool pressed) {
    if (m_keyboard < 0 || code <= KEY_RESERVED || code > KEY_COMPOSE)
        return;
    // Ctrl, Alt and F1 to F12 leave Game Mode for a text console. Nothing on
    // the bottom screen works there, so there would be no way back.
    const bool isFunction = (code >= KEY_F1 && code <= KEY_F10) || code == KEY_F11 || code == KEY_F12;
    if (pressed && isFunction && m_down.contains(KEY_LEFTCTRL) && m_down.contains(KEY_LEFTALT))
        return;
    if (pressed)
        m_down.insert(code);
    else if (!m_down.remove(code))
        return;

    if (m_sinceBurst.elapsed() > burstMs) {
        m_burst = 0;
    } else if (++m_burst == burstKeys) {
        usleep(burstMs * 1000);
        m_burst = 0;
    }
    m_sinceBurst.start();
    send(m_keyboard, {happened(EV_KEY, code, pressed)});
}

void KernelInput::move(qreal dx, qreal dy) {
    if (m_mouse >= 0)
        send(m_mouse, {happened(EV_REL, REL_X, m_x.take(dx)), happened(EV_REL, REL_Y, m_y.take(dy))});
}

void KernelInput::button(int code, bool pressed) {
    if (m_mouse >= 0)
        send(m_mouse, {happened(EV_KEY, code, pressed)});
}

// Programs read 120ths of a click, and older ones whole clicks.
void KernelInput::wheel(int code, int fineCode, qreal clicks, Steps &fine, Steps &whole) {
    send(m_mouse, {happened(EV_REL, fineCode, fine.take(clicks * 120)), happened(EV_REL, code, whole.take(clicks))});
}

void KernelInput::scroll(qreal dx, qreal dy) {
    if (m_mouse < 0)
        return;
    wheel(REL_HWHEEL, REL_HWHEEL_HI_RES, dx / wheelClick, m_fineWheel[0], m_wheel[0]);
    // A wheel turned away from the hand counts up, and moves the page the other way.
    wheel(REL_WHEEL, REL_WHEEL_HI_RES, -dy / wheelClick, m_fineWheel[1], m_wheel[1]);
}
