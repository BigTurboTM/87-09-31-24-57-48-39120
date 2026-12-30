#pragma once

#include "InputSink.h"
#include "TextField.h"
#include "pad/corrections.h"
#include "pad/padkeyboard.h"
#include "pad/trackpad.h"
#include "pad/typingmemory.h"

#include <QHash>
#include <QImage>
#include <QPointer>
#include <QQuickItem>
#include <QTimer>
#include <map>
#include <memory>
#include <optional>

// Lays out the keyboard and trackpad, and turns the fingers on them into input
// for the top screen. Pad.qml draws them.
class PadArea : public QQuickItem, private PadOutput {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(InputSink *output READ output WRITE setOutput NOTIFY outputChanged REQUIRED)
    // Physical pixels in one of ours, here and on the top screen.
    Q_PROPERTY(qreal pixelScale READ pixelScale WRITE setPixelScale NOTIFY arranged)
    Q_PROPERTY(qreal topScale MEMBER m_topScale)
    // The words that suggestions come from. word-model-en.bin is beside them.
    Q_PROPERTY(QString words MEMBER m_words)
    // False suggests nothing for words with a mistake.
    Q_PROPERTY(bool corrects MEMBER m_corrects WRITE setCorrects)
    // False leaves the text field to another on-screen keyboard.
    Q_PROPERTY(bool readsText MEMBER m_readsText WRITE setReadsText)
    // Something else is shown in place of the letters.
    Q_PROPERTY(bool lettersHidden MEMBER m_lettersHidden WRITE setLettersHidden NOTIFY arranged)
    // Only the letters with the bar, for one thumb, in the size of the bottom screen's keys
    // if it is smallWidth of the bottom screen's units wide. Has room at the top for a handle.
    Q_PROPERTY(bool small MEMBER m_small WRITE setSmall NOTIFY arranged)
    // Thumbs land elsewhere on every keyboard, so that is learned for each name.
    Q_PROPERTY(QString name MEMBER m_name)
    // Digits in place of the letters, for a PIN. They have no symbols.
    Q_PROPERTY(bool digits MEMBER m_digits WRITE setDigits NOTIFY arranged)
    // False leaves out the keys that do something here instead of typing.
    Q_PROPERTY(bool hasActions MEMBER m_hasActions WRITE setHasActions NOTIFY arranged)
    // Has a black strip along the top edge, above the trackpad. The suggestions are on it, but
    // only while typing. Otherwise it's for something else to draw on and to slide.
    Q_PROPERTY(bool hasStrip MEMBER m_hasStrip WRITE setHasStrip NOTIFY arranged)

    // Other pieces of glass in place of the letters, with corners of this radius.
    Q_PROPERTY(QList<QRectF> panes MEMBER m_panes WRITE setPanes)
    Q_PROPERTY(qreal paneRadius MEMBER m_paneRadius)

    // One map per key: x, y, width, height, label, shifted and named, and symbol
    // and shiftedSymbol, which a swipe down types.
    Q_PROPERTY(QVariantList keys READ keys NOTIFY arranged)
    Q_PROPERTY(QRectF trackpad READ trackpad NOTIFY arranged)
    Q_PROPERTY(QRectF letters READ letters NOTIFY arranged)
    // The bar with suggestions, or empty.
    Q_PROPERTY(QRectF bar READ bar NOTIFY arranged)
    // Empty while keys are in its place.
    Q_PROPERTY(QRectF strip READ strip NOTIFY arranged)
    // A hundredth of the bottom screen's narrow side.
    Q_PROPERTY(qreal unit READ unit NOTIFY arranged)
    // See GlassShape.
    Q_PROPERTY(QImage shape READ shape NOTIFY shaped)
    // See Reflection.
    Q_PROPERTY(QImage bend READ bend NOTIFY arranged)
    // The part of the top screen's width that is right above this one.
    Q_PROPERTY(qreal topShare READ topShare CONSTANT)
    // Counts up when other keys are down.
    Q_PROPERTY(int revision READ revision NOTIFY pressedChanged)
    Q_PROPERTY(bool shift READ shift NOTIFY pressedChanged)
    // Keys were pressed just now.
    Q_PROPERTY(bool typing READ typing NOTIFY typingChanged)
    // One map per suggestion: x, y, width, height, label and active.
    Q_PROPERTY(QVariantList suggestions READ suggestions NOTIFY suggestionsChanged)
    // The bar can be used now.
    Q_PROPERTY(bool suggesting READ suggesting NOTIFY suggestionsChanged)
    // The last suggestion couldn't be used, because there is other text now.
    Q_PROPERTY(bool refused READ refused NOTIFY suggestionsChanged)

public:
    explicit PadArea(QQuickItem *parent = nullptr);
    ~PadArea() override;

    InputSink *output() const { return m_output; }
    // Lets go of all keys first.
    void setOutput(InputSink *output);
    void setCorrects(bool corrects);
    qreal pixelScale() const { return m_scale; }
    void setPixelScale(qreal scale);
    void setReadsText(bool reads);
    void setLettersHidden(bool hidden);
    void setSmall(bool small);
    void setDigits(bool digits);
    void setHasActions(bool has);
    void setHasStrip(bool has);
    void setPanes(const QList<QRectF> &panes);
    QVariantList keys() const { return m_keyMaps; }
    QRectF trackpad() const { return m_trackpadBounds; }
    QRectF letters() const { return m_lettersBounds; }
    QRectF bar() const { return m_barBounds; }
    QRectF strip() const { return m_stripBounds; }
    bool suggesting() const { return !m_hasStrip || (m_wordsEnd.isActive() && m_hadWords); }
    static constexpr qreal smallWidth = 94;
    qreal unit() const { return m_small ? width() / smallWidth : qMin(width(), height()) / 100; }
    QImage shape() const { return m_shape; }
    QImage bend() const { return m_bend; }
    // They are 133 and 75 mm wide.
    static constexpr qreal topShare() { return 75.0 / 133; }
    int revision() const { return m_revision; }
    bool shift() const { return m_keyboard.isShiftActive(); }
    bool typing() const { return m_typing; }
    QVariantList suggestions() const { return m_suggestions; }
    bool refused() const { return !m_barBounds.isEmpty() && m_corrections && m_corrections->wasRefused(); }

    // The revision is only there so that QML asks again.
    Q_INVOKABLE bool isActive(int index, int revision) const;
    // How far a swipe down on the key is, up to 1 for the symbol.
    Q_INVOKABLE qreal swipeOn(int index, int revision) const;
    // The text may be another one now.
    Q_INVOKABLE void forgetText();

signals:
    void outputChanged();
    void arranged();
    void shaped();
    void pressedChanged();
    void typingChanged();
    void suggestionsChanged();
    // A text field got the focus.
    void textFieldEntered();
    // One of the keys that do something here instead of typing.
    void action(const QString &name);
    void stripTapped(qreal x);
    // How far a finger on the strip is from where it landed.
    void stripSlid(qreal way);
    // It is gone, and was this fast, in our pixels per second.
    void stripLeft(qreal speed);

protected:
    void componentComplete() override;
    // Works out the shape once per picture at most.
    void updatePolish() override;
    void geometryChange(const QRectF &newGeometry, const QRectF &oldGeometry) override;
    void itemChange(ItemChange change, const ItemChangeData &value) override;
    void touchEvent(QTouchEvent *event) override;
    void touchUngrabEvent() override;
    // A mouse is one finger.
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void mouseUngrabEvent() override;

private:
    struct Slot {
        const PadKey *key;
        QRectF bounds;
    };
    struct Finger {
        const PadKey *key = nullptr;
        // The key under it, which can be next to the letter that is probably meant.
        const PadKey *nearest = nullptr;
        QPointF landed;
        // Nothing is typed yet, because this can become a swipe.
        bool waiting = false;
        qreal swipe = 0;
        // What programs got, or null.
        const PadKey *typed = nullptr;
        // Runs out when it is no swipe.
        std::unique_ptr<QTimer> hold;
        // Runs out when the key counts as held.
        std::unique_ptr<QTimer> held;
        // Runs out when the finger is probably gone.
        std::unique_ptr<QTimer> still;
    };
    struct Sliding {
        QPointF landed;
        qreal x = 0, speed = 0;
        qint64 time = 0;
        // Moved far enough to be no tap.
        bool slides = false;
        // Landed where the suggestions were.
        bool onWords = false;
    };
    struct Resting {
        QPointF landed, at;
    };

    void key(int vk, bool down) override;
    void moveMouse(int deltaX, int deltaY) override;
    void mouseButton(Button button, bool down) override;
    void scroll(int amount) override;
    void scrollSideways(int amount) override;

    void arrange();
    void finishArranging();
    void arrangeRows(const QList<QList<PadLayout::Cell>> &rows, QRectF area, qreal gap);
    void arrangeRow(const QList<PadLayout::Cell> &row, QRectF area, qreal gap);
    // Returns how much of the area the columns take.
    qreal arrangeColumns(const QList<QList<const PadKey *>> &columns, QRectF area, qreal gap);
    void arrangeSuggestions();
    int suggestionAt(qreal x) const;
    const PadKey *keyAt(QPointF at) const;
    // The letter that a touch near the edge of another one is probably for.
    const PadKey *aim(const PadKey *nearest, QPointF at) const;
    // What the program says, if that is for this keyboard.
    void readField();
    QPoint toTrackpad(QPointF at) const;
    void fingerDown(int id, QPointF at, qint64 time);
    void fingerMoved(int id, QPointF at, qint64 time);
    void fingerUp(int id, QPointF at, qint64 time);
    void type(Finger &finger, const PadKey *key);
    // Types the letter, or the symbol if the swipe got as far as this.
    void typeWaiting(Finger &finger, qreal enough);
    // Something else happens now, so letters can't wait for the end of a swipe.
    void typeWaiting();
    void follow(Finger &finger, QPointF at);
    void letGo(int id);
    void endLinger();
    void useSuggestion(QPointF at);
    // Shows the suggestions for a while.
    void showWords();
    void hideWords();
    void slide(QPointF at, qint64 time);
    void endSlide(qint64 time);
    void releaseAll();
    void setTyping(bool typing);
    void showPressed();

    QPointer<InputSink> m_output;
    qreal m_scale = 1, m_topScale = 1;
    QString m_words, m_name = "main";
    bool m_corrects = true, m_readsText = false, m_lettersHidden = false, m_small = false, m_digits = false, m_hasActions = true, m_hasStrip = false, m_symbols = false, m_typing = false;
    // The second one runs while suggestions belong on the strip, if there were any since it started.
    QTimer m_typingEnds, m_wordsEnd;
    bool m_hadWords = false;

    QList<Slot> m_slots;
    QVariantList m_keyMaps, m_suggestions;
    QRectF m_trackpadBounds, m_lettersBounds, m_barBounds, m_stripBounds;
    QList<QRectF> m_panes;
    qreal m_paneRadius = 0;
    QImage m_shape, m_bend;
    int m_revision = 0;

    PadKeyboard m_keyboard;
    Trackpad m_trackpad;
    std::shared_ptr<TextField> m_field;
    std::shared_ptr<TypingMemory> m_memory;
    std::unique_ptr<Corrections> m_corrections;
    // All fingers with the time they landed, and those of them on keys.
    QHash<int, qint64> m_down;
    std::map<int, Finger> m_fingers;
    // The fingers that haven't slid away from where they landed on a key.
    QHash<int, Resting> m_resting;

    // A key whose finger is gone already, or null.
    const PadKey *m_lingering = nullptr;
    QTimer m_lingerEnds;

    // The suggestion that a finger is on, or empty.
    QString m_touchedSuggestion;
    int m_suggestionFinger = 0;
    QPointF m_suggestionStart;

    // The finger on the strip. There is only one.
    std::optional<Sliding> m_sliding;
    int m_slidingFinger = 0;
};
