#pragma once

#include "InputSink.h"

#include <linux/input-event-codes.h>

// Takes what is typed on the bottom screen for the shell itself, such as for the
// search in its apps. Capital letters don't matter there.
class KeyReader : public InputSink {
    Q_OBJECT
    QML_ELEMENT

public:
    using InputSink::InputSink;

    void key(int code, bool pressed) override {
        if (!pressed)
            return;
        if (code == KEY_BACKSPACE)
            emit erased();
        else if (code == KEY_ENTER)
            emit entered();
        else if (code == KEY_ESC)
            emit left();
        else if (const QString text = character(code); !text.isEmpty())
            emit typed(text);
    }
    void move(qreal, qreal) override {}
    void button(int, bool) override {}
    void scroll(qreal, qreal) override {}

    // On a US layout, or empty.
    static QString character(int code) {
        struct Row {
            int first;
            const char *keys;
        };
        static constexpr Row rows[] = {{KEY_1, "1234567890-="}, {KEY_Q, "qwertyuiop[]"}, {KEY_A, "asdfghjkl;'`"},
            {KEY_BACKSLASH, "\\zxcvbnm,./"}, {KEY_SPACE, " "}};
        for (const Row &row : rows)
            if (code >= row.first && code < row.first + int(qstrlen(row.keys)))
                return QString(QLatin1Char(row.keys[code - row.first]));
        return {};
    }

signals:
    void typed(const QString &text);
    void erased();
    void entered();
    void left();
};
