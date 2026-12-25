#pragma once

#include <QElapsedTimer>
#include <QQuickItem>
#include <QTimer>
#include <QtQml/qqmlregistration.h>

// Says when it's time to ask for the next picture of the top screen: after its window was drawn,
// but not before the interval since the last time is over. So it rests while nothing moves.
class FramePace : public QQuickItem {
    Q_OBJECT
    QML_ELEMENT
    // In milliseconds.
    Q_PROPERTY(int interval MEMBER m_interval NOTIFY intervalChanged)

public:
    explicit FramePace(QQuickItem *parent = nullptr);

signals:
    void intervalChanged();
    void due();

protected:
    void itemChange(ItemChange change, const ItemChangeData &value) override;

private:
    void drawn();

    int m_interval = 33;
    QMetaObject::Connection m_drawn;
    QElapsedTimer m_last;
    QTimer m_next;
};
