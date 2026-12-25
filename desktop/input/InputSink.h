#pragma once

#include <QObject>
#include <QtQml/qqmlregistration.h>

// Takes the keys and mouse moves of the bottom screen to the programs on the
// top one. Keys and buttons are Linux codes.
class InputSink : public QObject {
    Q_OBJECT
    QML_ELEMENT
    QML_UNCREATABLE("Use VirtualInput or KernelInput")

public:
    using QObject::QObject;

    // How far the page moves for one click of a mouse wheel.
    static constexpr qreal wheelClick = 18;

    Q_INVOKABLE virtual void key(int code, bool pressed) = 0;
    Q_INVOKABLE virtual void move(qreal dx, qreal dy) = 0;
    Q_INVOKABLE virtual void button(int code, bool pressed) = 0;
    // Down and to the right.
    Q_INVOKABLE virtual void scroll(qreal dx, qreal dy) = 0;
};
