#pragma once

#include "pad/reflection.h"

#include <QElapsedTimer>
#include <QImage>
#include <QPointer>
#include <QQuickItem>
#include <QTimer>
#include <QtQml/qqmlregistration.h>

// The light of the top screen on the bottom one, see Reflection.
//
// It looks at the item that shows the top screen whenever its window was drawn,
// so it rests while nothing moves.
class ScreenLight : public QObject {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(QQuickItem *source MEMBER m_source WRITE setSource NOTIFY sourceChanged)
    // Of the bottom screen, in hundredths of its narrow side.
    Q_PROPERTY(QSizeF units MEMBER m_units WRITE setUnits NOTIFY unitsChanged)
    // Leaves the processor and graphics to something more important.
    Q_PROPERTY(bool paused MEMBER m_paused WRITE setPaused NOTIFY pausedChanged)
    Q_PROPERTY(QImage streaks READ streaks NOTIFY changed)
    Q_PROPERTY(QImage glow READ glow NOTIFY changed)

public:
    explicit ScreenLight(QObject *parent = nullptr);

    void setSource(QQuickItem *source);
    void setUnits(QSizeF units);
    void setPaused(bool paused);
    QImage streaks() const { return m_reflection.streaks(); }
    QImage glow() const { return m_reflection.glow(); }

signals:
    void sourceChanged();
    void unitsChanged();
    void pausedChanged();
    void changed();
    // The next picture can be taken.
    void looked();

private:
    void drawn();
    void look();
    void show(const QImage &picture);

    Reflection m_reflection;
    QPointer<QQuickItem> m_source;
    QMetaObject::Connection m_drawn;
    QSizeF m_units;
    QElapsedTimer m_clock;
    // Looking draws the window too, which is no news.
    bool m_looking = false;
    bool m_paused = false;
    qint64 m_shownAt = 0;
    QTimer m_next, m_rest;
};
