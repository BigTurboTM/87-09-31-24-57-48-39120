#pragma once

#include "padoutput.h"

#include <QHash>
#include <QList>
#include <QPoint>
#include <QTimer>

// One of the fingers on the trackpad: the first moves the mouse, the second scrolls.
//
// Taps click, a tap followed by a touch drags, and a quick swipe goes on for a moment.
class TrackpadFinger : public QObject
{
public:
    TrackpadFinger(PadOutput* output, int index, QObject* parent = nullptr);

    // In pixels of a 1080 pixel high screen, and milliseconds
    void down(QPoint at, qint64 time, bool isNewFinger);
    void move(QPoint at, qint64 time);
    void up(qint64 time);
    void cancel();
    bool isCancelled() const { return m_Cancelled; }
    void setFingerCount(int count);

private:
    bool isWithinTap(QPoint at) const;
    bool isTap(qint64 time) const;
    bool isFlick(qint64 time) const;
    double speed() const;
    PadOutput::Button button();
    void click(PadOutput::Button button);
    void scrollBy(double deltaX, double deltaY, double absX, double absY);
    void glide();
    void stopTimers();

    PadOutput* m_Output;
    int m_Index;

    double m_PendingX = 0, m_PendingY = 0;
    QPoint m_Last, m_Original;
    qint64 m_OriginalTime = 0, m_LastMoveTime = 0;
    bool m_Cancelled = false, m_ConfirmedMove = false, m_ConfirmedDrag = false, m_ConfirmedScroll = false;
    double m_DistanceMoved = 0;
    int m_FingerCount = 0, m_MostFingers = 0;
    bool m_ClickedMiddle = false, m_ClickPending = false, m_DoubleClickPending = false;
    PadOutput::Button m_PendingButton = PadOutput::Left;
    bool m_Gliding = false, m_GlideScrolls = false;
    double m_VelocityX = 0, m_VelocityY = 0; // Pixels per millisecond

    QTimer m_ReleaseTimer, m_GlideTimer;
    // Runs while the finger that stays behind after scrolling must not move the mouse
    QTimer m_AfterScrollTimer;
};

// The fingers on the trackpad, by the ID that the system gives them
class Trackpad
{
public:
    explicit Trackpad(PadOutput* output);

    void fingerDown(int id, QPoint at, qint64 time);
    void fingerMoved(int id, QPoint at, qint64 time);
    void fingerUp(int id, qint64 time);
    void cancel();
    bool has(int id) const { return m_Ids.contains(id); }
    bool isTouched() const { return !m_Ids.isEmpty(); }

private:
    void setCount();

    TrackpadFinger m_First, m_Second;
    TrackpadFinger* m_Fingers[2];
    // Oldest first
    QList<int> m_Ids;
    QHash<int, QPoint> m_Places;
};
