#include "WindowTouches.h"

#include <QtTest>
#include <qpa/qwindowsysteminterface.h>

using Point = QWindowSystemInterface::TouchPoint;

class Screen : public QWindow {
public:
    explicit Screen(QRect at) {
        setGeometry(at);
        show();
    }
    QStringList seen;

protected:
    void touchEvent(QTouchEvent *event) override {
        for (const QEventPoint &point : event->points()) {
            if (point.state() == QEventPoint::Stationary)
                continue;
            const auto name = point.state() == QEventPoint::Pressed ? "down" : point.state() == QEventPoint::Released ? "up" : "move";
            seen << QString("%1 %2 %3,%4").arg(name).arg(point.id()).arg(point.position().x()).arg(point.position().y());
        }
        event->accept();
    }
};

// Tells of touches as Qt's Wayland part does: with all fingers, and the window touched last.
class TouchesTest : public QObject {
    Q_OBJECT
    QPointingDevice *device = QTest::createTouchDevice();
    QMap<int, Point> fingers;

    void send(QWindow *last, int id, QEventPoint::State state, QPoint at = {}) {
        for (Point &finger : fingers)
            finger.state = QEventPoint::Stationary;
        Point &finger = fingers[id];
        finger.id = id;
        finger.state = state;
        if (last && state != QEventPoint::Released)
            finger.area = QRectF(QPointF(last->mapToGlobal(at)) - QPointF(4, 4), QSizeF(8, 8));
        QWindowSystemInterface::handleTouchEvent<QWindowSystemInterface::SynchronousDelivery>(last, device, fingers.values());
        if (state == QEventPoint::Released)
            fingers.remove(id);
    }

private slots:
    void eachWindowHasItsFingers() {
        Screen top({0, 0, 400, 300}), bottom({0, 300, 400, 300});
        send(&bottom, 0, QEventPoint::Pressed, {50, 60});
        send(&top, 1, QEventPoint::Pressed, {200, 100});
        // As if on the top one.
        send(&top, 0, QEventPoint::Updated, {55, 60});
        send(&top, 1, QEventPoint::Released);
        send(&top, 0, QEventPoint::Updated, {60, 60});
        send(&top, 1, QEventPoint::Pressed, {10, 20});
        send(&top, 0, QEventPoint::Released);
        send(&top, 1, QEventPoint::Updated, {10, 30});
        send(&top, 1, QEventPoint::Released);
        QCOMPARE(top.seen, QStringList({"down 1 200,100", "up 1 200,100", "down 1 10,20", "move 1 10,30", "up 1 10,30"}));
        QCOMPARE(bottom.seen, QStringList({"down 0 50,60", "move 0 55,60", "move 0 60,60", "up 0 60,60"}));
    }

    void theOtherWindowCloses() {
        Screen bottom({0, 300, 400, 300});
        {
            Screen top({0, 0, 400, 300});
            send(&bottom, 0, QEventPoint::Pressed, {50, 60});
            send(&top, 1, QEventPoint::Pressed, {200, 100});
        }
        send(nullptr, 1, QEventPoint::Released);
        send(nullptr, 0, QEventPoint::Released);
        send(&bottom, 0, QEventPoint::Pressed, {70, 80});
        send(&bottom, 0, QEventPoint::Released);
        QCOMPARE(bottom.seen, QStringList({"down 0 50,60", "up 0 50,60", "down 0 70,80", "up 0 70,80"}));
    }

    void oneWindowTwoFingers() {
        Screen top({0, 0, 400, 300});
        send(&top, 0, QEventPoint::Pressed, {50, 60});
        send(&top, 1, QEventPoint::Pressed, {200, 100});
        send(&top, 0, QEventPoint::Updated, {51, 60});
        send(&top, 0, QEventPoint::Released);
        send(&top, 1, QEventPoint::Released);
        QCOMPARE(top.seen, QStringList({"down 0 50,60", "down 1 200,100", "move 0 51,60", "up 0 51,60", "up 1 200,100"}));
    }
};

int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    const bool fixed = !qEnvironmentVariableIsSet("PLAIN_QT");
    std::unique_ptr<WindowTouches> touches(fixed ? new WindowTouches : nullptr);
    TouchesTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "touches_test.moc"
