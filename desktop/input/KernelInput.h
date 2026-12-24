#pragma once

#include "InputSink.h"

#include <QElapsedTimer>
#include <QSet>

// A keyboard and a mouse that look like real ones to the whole system.
//
// For Game Mode, where the bottom screen has a compositor of its own, and what
// VirtualInput sends would stay there. The kernel lets go of all keys when this
// program ends or the Thor goes to sleep.
class KernelInput : public InputSink {
    Q_OBJECT
    QML_ELEMENT
    QML_SINGLETON
    // False if we may not create them.
    Q_PROPERTY(bool available READ available CONSTANT)

public:
    explicit KernelInput(QObject *parent = nullptr);
    ~KernelInput() override;

    bool available() const { return m_keyboard >= 0 && m_mouse >= 0; }

    void key(int code, bool pressed) override;
    void move(qreal dx, qreal dy) override;
    void button(int code, bool pressed) override;
    void scroll(qreal dx, qreal dy) override;

private:
    // What is left of a movement after whole steps were sent.
    struct Steps {
        qreal rest = 0;
        int take(qreal distance);
    };

    void wheel(int code, int fineCode, qreal clicks, Steps &fine, Steps &whole);

    int m_keyboard = -1, m_mouse = -1;
    QSet<int> m_down;
    Steps m_x, m_y, m_wheel[2], m_fineWheel[2];
    QElapsedTimer m_sinceBurst;
    int m_burst = 0;
};
