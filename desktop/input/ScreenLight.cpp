#include "ScreenLight.h"

#include <QQuickItemGrabResult>
#include <QQuickWindow>
#include <cmath>

namespace {
// The part of the top picture's width that is right above the bottom screen:
// they are 133 and 75 mm wide.
constexpr float widthBelow = 75.0f / 133;
constexpr int intervalMs = 50;
constexpr int restMs = 30;
// In which the light goes most of the way to a new picture.
constexpr float delayMs = 18;
}

ScreenLight::ScreenLight(QObject *parent) : QObject(parent) {
    m_clock.start();
    m_next.setSingleShot(true);
    m_next.setTimerType(Qt::PreciseTimer);
    connect(&m_next, &QTimer::timeout, this, &ScreenLight::look);
    m_rest.setSingleShot(true);
    m_rest.setInterval(restMs);
    connect(&m_rest, &QTimer::timeout, this, [this]() { m_looking = false; });
    m_reflection.follow(Reflection::source(QImage()), 1);
}

void ScreenLight::setSource(QQuickItem *source) {
    if (m_source == source)
        return;
    disconnect(m_drawn);
    m_source = source;
    if (source) {
        auto watch = [this](QQuickWindow *window) {
            disconnect(m_drawn);
            if (window)
                m_drawn = connect(window, &QQuickWindow::frameSwapped, this, &ScreenLight::drawn, Qt::QueuedConnection);
        };
        connect(source, &QQuickItem::windowChanged, this, watch);
        watch(source->window());
    }
    emit sourceChanged();
}

void ScreenLight::setUnits(QSizeF units) {
    // Not a number before there is a layout.
    if (m_units == units || !(units.width() > 0 && units.height() > 0))
        return;
    m_units = units;
    m_reflection.setPlace(units.width(), units.height(), widthBelow);
    m_reflection.render();
    emit unitsChanged();
    emit changed();
}

void ScreenLight::setPaused(bool paused) {
    if (m_paused == paused)
        return;
    m_paused = paused;
    emit pausedChanged();
    drawn();
}

void ScreenLight::drawn() {
    if (!m_paused && !m_looking && !m_next.isActive())
        m_next.start(qMax<qint64>(0, m_shownAt + intervalMs - m_clock.elapsed()));
}

void ScreenLight::look() {
    if (m_paused || !m_source || !m_source->window() || !m_source->isVisible())
        return;
    // Twice as large as needed, to be made smaller smoothly.
    auto result = m_source->grabToImage(QSize(2 * Reflection::k_SourceWidth, 2 * Reflection::k_SourceHeight));
    if (!result)
        return;
    m_rest.stop();
    m_looking = true;
    connect(result.get(), &QQuickItemGrabResult::ready, this, [this, result]() {
        show(result->image());
        disconnect(result.get(), nullptr, this, nullptr);
    });
}

void ScreenLight::show(const QImage &picture) {
    const qint64 now = m_clock.elapsed();
    const float step = 1 - std::exp((m_shownAt - now) / delayMs);
    m_shownAt = now;
    if (!picture.isNull() && m_reflection.follow(Reflection::source(picture), step)) {
        m_reflection.render();
        m_looking = false;
        emit changed();
    } else {
        m_rest.start();
    }
    emit looked();
}
