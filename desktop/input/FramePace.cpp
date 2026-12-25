#include "FramePace.h"

#include <QQuickWindow>

FramePace::FramePace(QQuickItem *parent) : QQuickItem(parent) {
    m_last.start();
    m_next.setSingleShot(true);
    m_next.setTimerType(Qt::PreciseTimer);
    connect(&m_next, &QTimer::timeout, this, [this]() {
        m_last.restart();
        emit due();
    });
}

void FramePace::itemChange(ItemChange change, const ItemChangeData &value) {
    if (change == ItemSceneChange) {
        disconnect(m_drawn);
        if (value.window)
            m_drawn = connect(value.window, &QQuickWindow::frameSwapped, this, &FramePace::drawn, Qt::QueuedConnection);
    }
    QQuickItem::itemChange(change, value);
}

void FramePace::drawn() {
    if (!m_next.isActive())
        m_next.start(qMax<qint64>(0, m_interval - m_last.elapsed()));
}
