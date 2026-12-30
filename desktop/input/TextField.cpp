#include "TextField.h"
#include "Globals.h"

#include <QGuiApplication>
#include <wayland-client.h>

#include "input-method-unstable-v2.h"

namespace {
// From text-input-unstable-v3.
constexpr uint32_t hintHidden = 0x40, hintSensitive = 0x80, purposePassword = 8, purposePin = 9;
}

struct TextField::Listener {
    static TextField *self(void *data) { return static_cast<TextField *>(data); }

    static constexpr zwp_input_method_v2_listener table = {
        .activate = [](void *data, zwp_input_method_v2 *) {
            self(data)->m_pending = State{.active = true};
            self(data)->m_isNew = true;
        },
        .deactivate = [](void *data, zwp_input_method_v2 *) {
            self(data)->m_pending = State{};
            self(data)->m_isNew = true;
        },
        .surrounding_text = [](void *data, zwp_input_method_v2 *, const char *text, uint32_t cursor, uint32_t) {
            // Web pages end a line with a space that doesn't break.
            self(data)->m_pending.before = QByteArray(text).left(cursor).replace("\xC2\xA0", " ");
        },
        .text_change_cause = [](void *, zwp_input_method_v2 *, uint32_t) {},
        .content_type = [](void *data, zwp_input_method_v2 *, uint32_t hint, uint32_t purpose) {
            self(data)->m_pending.secret = (hint & (hintHidden | hintSensitive)) || purpose == purposePassword || purpose == purposePin;
        },
        .done = [](void *data, zwp_input_method_v2 *) {
            TextField *field = self(data);
            field->m_current = field->m_pending;
            if (std::exchange(field->m_isNew, false))
                emit field->entered();
        },
        .unavailable = [](void *data, zwp_input_method_v2 *) {
            // The other keyboard may be about to stop.
            self(data)->stop();
            self(data)->m_retry.start();
        },
    };
};

std::shared_ptr<TextField> TextField::shared() {
    static std::weak_ptr<TextField> current;
    auto field = current.lock();
    if (!field)
        current = field = std::make_shared<TextField>();
    return field;
}

TextField::TextField() {
    m_retry.setSingleShot(true);
    m_retry.setInterval(1000);
    connect(&m_retry, &QTimer::timeout, this, &TextField::start);
}

TextField::~TextField() {
    if (!qGuiApp || !qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>())
        return;
    stop();
    if (m_manager)
        zwp_input_method_manager_v2_destroy(m_manager);
}

void TextField::setWatching(const QObject *who, bool watching) {
    if (watching)
        m_watching.insert(who);
    else
        m_watching.remove(who);
    if (!m_watching.isEmpty()) {
        start();
    } else {
        m_retry.stop();
        stop();
    }
}

void TextField::start() {
    if (m_method)
        return;
    if (!m_manager)
        m_manager = static_cast<zwp_input_method_manager_v2 *>(Globals::bind(&zwp_input_method_manager_v2_interface, 1));
    if (!m_manager)
        return;
    auto *app = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
    m_method = zwp_input_method_manager_v2_get_input_method(m_manager, app->seat());
    zwp_input_method_v2_add_listener(m_method, &Listener::table, this);
    wl_display_flush(app->display());
}

void TextField::stop() {
    if (!m_method)
        return;
    zwp_input_method_v2_destroy(m_method);
    m_method = nullptr;
    m_pending = m_current = State{};
    wl_display_flush(qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>()->display());
    emit entered();
}
