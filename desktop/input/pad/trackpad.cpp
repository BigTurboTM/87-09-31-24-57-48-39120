#include "trackpad.h"

#include <cmath>

// A finger that gets this far from where it landed isn't tapping: 1.3 mm on the Thor, as in Android and libinput
static constexpr int k_TapDistance = 21;
// Including the way back, because fingers wobble
static constexpr int k_TapPath = 30;
// A quick swipe can be shorter than that. Thumbs roll less, or more slowly, while they tap.
static constexpr int k_FlickDistance = 15;
static constexpr double k_FlickSpeed = 0.3; // Pixels per millisecond, from landing to lifting
static constexpr int k_TapTimeMs = 230;
static constexpr int k_ScrollFactorX = 2, k_ScrollFactorY = 3;
static constexpr double k_AccelerationThreshold = 8.0;
static constexpr double k_GlideFriction = 0.93;
static constexpr double k_GlideThreshold = 0.8; // Pixels per millisecond
static constexpr int k_GlideFrameMs = 10;
static constexpr int k_VelocityDecayMs = 50;
static constexpr int k_AfterScrollMs = 200;

TrackpadFinger::TrackpadFinger(PadOutput* output, int index, QObject* parent)
    : QObject(parent),
      m_Output(output),
      m_Index(index)
{
    m_ReleaseTimer.setSingleShot(true);
    m_ReleaseTimer.setInterval(k_TapTimeMs);
    connect(&m_ReleaseTimer, &QTimer::timeout, this, [this]() {
        if (m_ClickPending) {
            m_Output->mouseButton(m_PendingButton, false);
            m_ClickPending = false;
        }
        m_DoubleClickPending = false;
    });
    m_GlideTimer.setTimerType(Qt::PreciseTimer);
    m_GlideTimer.setInterval(k_GlideFrameMs);
    connect(&m_GlideTimer, &QTimer::timeout, this, &TrackpadFinger::glide);
    m_AfterScrollTimer.setSingleShot(true);
    m_AfterScrollTimer.setInterval(k_AfterScrollMs);
}

void TrackpadFinger::stopTimers()
{
    m_ReleaseTimer.stop();
    m_GlideTimer.stop();
    m_AfterScrollTimer.stop();
}

bool TrackpadFinger::isWithinTap(QPoint at) const
{
    return std::hypot(at.x() - m_Original.x(), at.y() - m_Original.y()) <= k_TapDistance;
}

bool TrackpadFinger::isTap(qint64 time) const
{
    return !m_ConfirmedDrag && !m_ConfirmedMove && !m_ConfirmedScroll && m_Index + 1 == m_MostFingers &&
           isWithinTap(m_Last) && time - m_OriginalTime <= k_TapTimeMs;
}

bool TrackpadFinger::isFlick(qint64 time) const
{
    double distance = std::hypot(m_Last.x() - m_Original.x(), m_Last.y() - m_Original.y());
    return time > m_OriginalTime && distance >= k_FlickDistance && distance >= k_FlickSpeed * (time - m_OriginalTime);
}

double TrackpadFinger::speed() const
{
    return std::hypot(m_VelocityX, m_VelocityY);
}

PadOutput::Button TrackpadFinger::button()
{
    if (m_FingerCount == 2) {
        return PadOutput::Right;
    }
    if (m_FingerCount == 3) {
        m_ClickedMiddle = true;
        return PadOutput::Middle;
    }
    return PadOutput::Left;
}

void TrackpadFinger::click(PadOutput::Button button)
{
    m_Output->mouseButton(button, true);
    m_Output->mouseButton(button, false);
}

void TrackpadFinger::down(QPoint at, qint64 time, bool isNewFinger)
{
    if (m_Gliding) {
        m_Gliding = false;
        stopTimers();
        if (m_ConfirmedDrag) {
            m_Output->mouseButton(m_PendingButton, false);
            m_ConfirmedDrag = false;
        }
    }

    m_Original = m_Last = at;
    m_PendingX = m_PendingY = 0;

    if (isNewFinger) {
        m_ClickedMiddle = false;
        m_AfterScrollTimer.stop();
        m_MostFingers = m_FingerCount;
        m_OriginalTime = m_LastMoveTime = time;
        m_Cancelled = m_ConfirmedMove = m_ConfirmedScroll = false;
        m_DistanceMoved = 0;
        m_VelocityX = m_VelocityY = 0;
        if (m_ClickPending) {
            m_ClickPending = false;
            m_DoubleClickPending = true;
            m_ConfirmedDrag = true;
        }
    }
    else if (!m_ConfirmedMove && (m_FingerCount == 2 || (m_FingerCount == 1 && !m_ClickedMiddle))) {
        // One of three or two fingers was lifted, so this was a tap with all of them
        click(m_FingerCount == 2 ? PadOutput::Middle : PadOutput::Right);
        m_ClickedMiddle = m_FingerCount == 2;
        m_ClickPending = m_DoubleClickPending = m_ConfirmedDrag = false;
    }
}

void TrackpadFinger::up(qint64 time)
{
    if (m_Cancelled) {
        return;
    }

    // Someone who stops before lifting the finger doesn't want the mouse to go on
    qint64 sinceMove = time - m_LastMoveTime;
    if (sinceMove > 0) {
        double decay = qMax(0.0, 1.0 - (double)sinceMove / k_VelocityDecayMs);
        m_VelocityX *= decay;
        m_VelocityY *= decay;
    }

    if (!m_ConfirmedMove && !m_ConfirmedDrag && isFlick(time)) {
        m_ConfirmedMove = true;
        QPoint way = m_Last - m_Original;
        m_VelocityX = (double)way.x() / (time - m_OriginalTime);
        m_VelocityY = (double)way.y() / (time - m_OriginalTime);
    }

    PadOutput::Button pressed = button();
    if (m_DoubleClickPending) {
        stopTimers();
        m_Output->mouseButton(pressed, false);
        click(pressed);
        m_ClickPending = m_DoubleClickPending = m_ConfirmedDrag = false;
    }
    else if (m_ConfirmedDrag) {
        stopTimers();
        if (speed() > k_GlideThreshold) {
            m_PendingButton = pressed;
            m_Gliding = true;
            m_GlideScrolls = false;
            m_GlideTimer.start();
        }
        else {
            m_Output->mouseButton(pressed, false);
            m_ConfirmedDrag = false;
        }
    }
    else if (isTap(time)) {
        // Stays down for a moment, because the next touch may turn this into a drag
        m_Output->mouseButton(pressed, true);
        m_PendingButton = pressed;
        m_ClickPending = true;
        stopTimers();
        m_ReleaseTimer.start();
    }
    else if (m_ConfirmedMove && speed() > k_GlideThreshold && (m_ConfirmedScroll || m_MostFingers == 1)) {
        m_Gliding = true;
        m_GlideScrolls = m_ConfirmedScroll;
        m_GlideTimer.start();
    }
}

void TrackpadFinger::glide()
{
    double deltaX = m_VelocityX * k_GlideFrameMs, deltaY = m_VelocityY * k_GlideFrameMs;
    if (m_GlideScrolls) {
        scrollBy(deltaX, deltaY, std::abs(deltaX), std::abs(deltaY));
    }
    else {
        m_PendingX += deltaX;
        m_PendingY += deltaY;
        int x = (int)m_PendingX, y = (int)m_PendingY;
        if (x != 0 || y != 0) {
            m_Output->moveMouse(x, y);
            m_PendingX -= x;
            m_PendingY -= y;
        }
    }

    m_VelocityX *= k_GlideFriction;
    m_VelocityY *= k_GlideFriction;
    if (speed() * k_GlideFrameMs < 0.5) {
        m_Gliding = false;
        m_GlideTimer.stop();
        if (m_ConfirmedDrag) {
            m_Output->mouseButton(m_PendingButton, false);
            m_ConfirmedDrag = false;
        }
    }
}

// Mostly along one direction, unless both are about the same
void TrackpadFinger::scrollBy(double deltaX, double deltaY, double absX, double absY)
{
    auto send = [this](bool sideways, double amount) {
        int whole = (int)amount;
        if (whole == 0) {
            return;
        }
        if (sideways) {
            m_Output->scrollSideways(whole);
        }
        else {
            m_Output->scroll(whole);
        }
    };
    if (absX > absY) {
        send(true, -deltaX * k_ScrollFactorX);
        if (absY * 1.05 > absX) {
            send(false, deltaY * k_ScrollFactorY);
        }
    }
    else {
        send(false, deltaY * k_ScrollFactorY);
        if (absX * 1.05 >= absY) {
            send(true, -deltaX * k_ScrollFactorX);
        }
    }
}

void TrackpadFinger::move(QPoint at, qint64 time)
{
    if (m_Cancelled || at == m_Last) {
        return;
    }

    if (!m_ConfirmedMove && !m_ConfirmedDrag) {
        m_DistanceMoved += std::hypot(at.x() - m_Last.x(), at.y() - m_Last.y());
        m_ConfirmedMove = !isWithinTap(at) || m_DistanceMoved >= k_TapPath;
    }
    if (m_DoubleClickPending) {
        m_DoubleClickPending = false;
        m_ConfirmedDrag = true;
    }

    // Slow movements are more precise, fast ones go further
    QPoint raw = at - m_Last;
    double factor = std::cbrt(std::hypot(raw.x(), raw.y()) / k_AccelerationThreshold);
    double deltaX = raw.x() * factor, deltaY = raw.y() * factor;

    qint64 elapsed = time - m_LastMoveTime;
    if (elapsed > 0 && (m_ConfirmedMove || m_ConfirmedDrag)) {
        bool isFirst = m_VelocityX == 0 && m_VelocityY == 0;
        double share = isFirst ? 1 : 0.2;
        m_VelocityX += (deltaX / elapsed - m_VelocityX) * share;
        m_VelocityY += (deltaY / elapsed - m_VelocityY) * share;
    }
    m_LastMoveTime = time;
    m_Last = at;

    m_PendingX += deltaX;
    m_PendingY += deltaY;
    int x = (int)m_PendingX, y = (int)m_PendingY;
    m_PendingX -= x;
    m_PendingY -= y;

    if (m_FingerCount == 1 || (m_Index == 1 && m_ConfirmedDrag)) {
        if ((x != 0 || y != 0) && !(m_FingerCount == 1 && m_AfterScrollTimer.isActive())) {
            m_Output->moveMouse(x, y);
        }
    }
    else if (m_Index == 1 && m_FingerCount == 2) {
        m_ConfirmedScroll = m_ConfirmedMove;
        if (m_ConfirmedScroll) {
            scrollBy(x, y, std::abs(raw.x()), std::abs(raw.y()));
        }
    }
}

void TrackpadFinger::cancel()
{
    m_Cancelled = true;
    if (m_Gliding) {
        m_Gliding = false;
        stopTimers();
    }
    if (m_ClickPending || m_ConfirmedDrag) {
        m_Output->mouseButton(m_ClickPending ? m_PendingButton : button(), false);
        m_ClickPending = m_DoubleClickPending = m_ConfirmedDrag = false;
        m_ReleaseTimer.stop();
    }
}

void TrackpadFinger::setFingerCount(int count)
{
    if (m_FingerCount == 2 && count == 1) {
        m_AfterScrollTimer.start();
    }
    else if (m_FingerCount == 1 && count == 2) {
        m_AfterScrollTimer.stop();
    }

    if (count < m_FingerCount && m_ConfirmedDrag && !m_Gliding) {
        m_Output->mouseButton(button(), false);
        m_ConfirmedDrag = m_ConfirmedMove = m_ConfirmedScroll = false;
        m_ClickPending = m_DoubleClickPending = false;
    }

    m_FingerCount = count;
    m_MostFingers = qMax(m_MostFingers, count);
}

Trackpad::Trackpad(PadOutput* output)
    : m_First(output, 0),
      m_Second(output, 1),
      m_Fingers { &m_First, &m_Second }
{
}

void Trackpad::setCount()
{
    for (TrackpadFinger* finger : m_Fingers) {
        finger->setFingerCount(m_Ids.size());
    }
}

void Trackpad::fingerDown(int id, QPoint at, qint64 time)
{
    if (has(id)) {
        return;
    }
    m_Ids.append(id);
    m_Places.insert(id, at);
    setCount();
    if (m_Ids.size() <= 2) {
        m_Fingers[m_Ids.size() - 1]->down(at, time, true);
    }
}

void Trackpad::fingerMoved(int id, QPoint at, qint64 time)
{
    int position = m_Ids.indexOf(id);
    if (position >= 0) {
        m_Places.insert(id, at);
    }
    if (position == 0 || position == 1) {
        m_Fingers[position]->move(at, time);
    }
}

void Trackpad::fingerUp(int id, qint64 time)
{
    int position = m_Ids.indexOf(id);
    if (position < 0) {
        return;
    }
    if (position < 2) {
        m_Fingers[position]->up(time);
    }
    m_Ids.removeAt(position);
    m_Places.remove(id);
    setCount();
    if (position == 0 && !m_Ids.isEmpty() && !m_First.isCancelled()) {
        // The second finger takes over as the first
        m_First.down(m_Places.value(m_Ids.first()), time, false);
    }
}

void Trackpad::cancel()
{
    for (TrackpadFinger* finger : m_Fingers) {
        finger->cancel();
    }
    m_Ids.clear();
    m_Places.clear();
    setCount();
}
