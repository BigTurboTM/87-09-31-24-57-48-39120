#include "PadArea.h"
#include "pad/glassshape.h"
#include "pad/reflection.h"

#include <QFileInfo>
#include <QStandardPaths>
#include <cmath>
#include <limits>
#include <linux/input-event-codes.h>

namespace {

// As long as programs wait before they repeat a key.
constexpr int heldMs = 400;
// How long after a key another one probably follows.
constexpr int typingMs = 700;
// The bottom screen's touch panel is read slowly. It can miss that a finger lifts
// when another one lands right after, and then moves the first finger there. A
// finger that slides gets there in smaller steps, and thumbs roll less than that.
constexpr qreal jump = 6, roll = 2;
// It can also miss that the last finger lifts. A real one hardly ever rests this
// long without moving a little. Keys like Backspace are held on purpose more often.
constexpr int stillMs = 2000, stillLongMs = 5000;
// A finger that rests on a letter this long without moving down holds the letter.
constexpr int holdMs = 200;
// How long a key stays down at least. Games look for keys once per frame, and a
// letter is often typed only as the finger lifts.
constexpr int lingerMs = 40;
// How far a swipe goes for the symbol, as a share of the key's height.
constexpr qreal swipeShare = 0.33;
// A quick swipe can get this far between two readings of the panel. The key below is further away.
constexpr qreal swipeJump = 11;
// In units, like all sizes here.
constexpr qreal margin = 1.8, keyGap = 1, sideWidth = 13, keyRadius = 2.1;
// The strip, and the space for suggestions between what else is on it.
constexpr qreal stripHeight = 48 / 4.32, stripSide = 70 / 4.32;
// A finger on it slides from here on. Thumbs move less than that while they tap.
constexpr qreal slideStart = 5 / 4.32;
// The suggestions stay on it this long after the last key.
constexpr int wordsMs = 2500;
// A finger that rested this long before it lifts has no speed left.
constexpr int restedMs = 80;
// The small keyboard's edges, above its bar, down to its letters, and right of its bar for a button.
constexpr qreal smallEdge = 1.5, smallTop = 3.4, smallLetters = 11, smallRight = 9.6;
// Keys with a name instead of a character are a little darker.
constexpr float keyStrength = 1.05f, namedKeyStrength = .85f;
// How far one of 120 parts of a wheel click goes, so that the page follows the fingers.
constexpr qreal wheelPart = InputSink::wheelClick / 120;
constexpr int mouseId = -1;

QVariantMap toMap(const QRectF &bounds) {
    return {{"x", bounds.x()}, {"y", bounds.y()}, {"width", bounds.width()}, {"height", bounds.height()}};
}

// 0 inside.
qreal distance(const QRectF &bounds, QPointF at) {
    const qreal dx = qMax(0.0, qMax(bounds.left() - at.x(), at.x() - bounds.right()));
    const qreal dy = qMax(0.0, qMax(bounds.top() - at.y(), at.y() - bounds.bottom()));
    return std::hypot(dx, dy);
}

// Letters and digits have the number of their character.
int toLinux(int vk) {
    static const QHash<int, int> codes = [] {
        QHash<int, int> codes = {
            {PadKey::k_Shift, KEY_LEFTSHIFT}, {PadKey::k_Ctrl, KEY_LEFTCTRL}, {PadKey::k_Alt, KEY_LEFTALT},
            {PadKey::k_Win, KEY_LEFTMETA}, {0x08, KEY_BACKSPACE}, {0x09, KEY_TAB}, {0x0D, KEY_ENTER}, {0x1B, KEY_ESC},
            {0x20, KEY_SPACE}, {0x21, KEY_PAGEUP}, {0x22, KEY_PAGEDOWN}, {0x23, KEY_END}, {0x24, KEY_HOME},
            {0x25, KEY_LEFT}, {0x26, KEY_UP}, {0x27, KEY_RIGHT}, {0x28, KEY_DOWN}, {0x2E, KEY_DELETE},
            {0xBA, KEY_SEMICOLON}, {0xBB, KEY_EQUAL}, {0xBC, KEY_COMMA}, {0xBD, KEY_MINUS}, {0xBE, KEY_DOT},
            {0xBF, KEY_SLASH}, {0xC0, KEY_GRAVE}, {0xDB, KEY_LEFTBRACE}, {0xDC, KEY_BACKSLASH},
            {0xDD, KEY_RIGHTBRACE}, {0xDE, KEY_APOSTROPHE}, {'0', KEY_0},
        };
        for (int i = 0; i < 9; i++)
            codes.insert('1' + i, KEY_1 + i);
        const std::pair<const char *, int> rows[] = {{"QWERTYUIOP", KEY_Q}, {"ASDFGHJKL", KEY_A}, {"ZXCVBNM", KEY_Z}};
        for (const auto &[letters, first] : rows)
            for (int i = 0; letters[i]; i++)
                codes.insert(letters[i], first + i);
        for (int i = 0; i < 10; i++)
            codes.insert(0x70 + i, KEY_F1 + i);
        codes.insert(0x7A, KEY_F11);
        codes.insert(0x7B, KEY_F12);
        return codes;
    }();
    return codes.value(vk, KEY_RESERVED);
}

} // namespace

PadArea::PadArea(QQuickItem *parent) : QQuickItem(parent), m_keyboard(this), m_trackpad(this), m_field(TextField::shared()) {
    // Otherwise Qt drops all but the last of a finger's moves between two pictures. If one
    // takes long, a swipe looks like a jump then, and a letter is lost if the panel missed
    // a lift. Qt reads this at the first touch.
    qputenv("QML_NO_TOUCH_COMPRESSION", "1");
    setAcceptTouchEvents(true);
    setAcceptedMouseButtons(Qt::LeftButton);
    m_typingEnds.setSingleShot(true);
    m_typingEnds.setInterval(typingMs);
    connect(&m_typingEnds, &QTimer::timeout, this, [this]() { setTyping(false); });
    m_wordsEnd.setSingleShot(true);
    m_wordsEnd.setInterval(wordsMs);
    connect(&m_wordsEnd, &QTimer::timeout, this, [this]() {
        if (!m_touchedSuggestion.isEmpty()) {
            m_wordsEnd.start();
            return;
        }
        m_hadWords = false;
        emit suggestionsChanged();
    });
    m_lingerEnds.setSingleShot(true);
    m_lingerEnds.setInterval(lingerMs);
    connect(&m_lingerEnds, &QTimer::timeout, this, &PadArea::endLinger);
}

PadArea::~PadArea() {
    m_field->disconnect(this);
    m_field->setWatching(this, false);
    releaseAll();
    // What was typed is learned once it's over.
    forgetText();
}

void PadArea::componentComplete() {
    m_memory = TypingMemory::shared(
        m_words, QFileInfo(m_words).path() + "/word-model-en.bin",
        QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/pond-interface/learned-words.json");
    m_corrections = std::make_unique<Corrections>(&m_keyboard, m_memory.get(), m_name);
    m_corrections->setTextCheck([this](const QByteArray &text) {
        using Result = Corrections::CheckResult;
        return !m_readsText || !m_field->isKnown() ? Result::Unknown : m_field->before().endsWith(text) ? Result::Same : Result::Different;
    });
    connect(m_corrections.get(), &Corrections::changed, this, &PadArea::arrangeSuggestions);
    connect(m_field.get(), &TextField::entered, this, &PadArea::readField);
    readField();
    QQuickItem::componentComplete();
    arrange();
}

// Output

void PadArea::key(int vk, bool down) {
    if (m_output)
        m_output->key(toLinux(vk), down);
}

void PadArea::moveMouse(int deltaX, int deltaY) {
    if (m_output)
        m_output->move(deltaX / m_topScale, deltaY / m_topScale);
}

void PadArea::mouseButton(Button button, bool down) {
    if (!m_output)
        return;
    m_output->button(button == PadOutput::Left ? BTN_LEFT : button == PadOutput::Right ? BTN_RIGHT : BTN_MIDDLE, down);
    // The cursor can be somewhere else now.
    if (down)
        forgetText();
}

void PadArea::scroll(int amount) {
    if (m_output)
        m_output->scroll(0, -amount * wheelPart);
}

void PadArea::scrollSideways(int amount) {
    if (m_output)
        m_output->scroll(amount * wheelPart, 0);
}

void PadArea::forgetText() {
    if (m_corrections)
        m_corrections->forget();
    hideWords();
}

void PadArea::setOutput(InputSink *output) {
    if (m_output == output)
        return;
    releaseAll();
    forgetText();
    m_output = output;
    emit outputChanged();
}

void PadArea::setCorrects(bool corrects) {
    if (m_corrects == corrects)
        return;
    m_corrects = corrects;
    forgetText();
    if (m_corrections)
        m_corrections->setEnabled(m_corrects && !(m_readsText && m_field->isSecret()));
}

void PadArea::setReadsText(bool reads) {
    if (m_readsText == reads)
        return;
    m_readsText = reads;
    m_field->setWatching(this, reads);
    if (m_corrections)
        readField();
}

void PadArea::readField() {
    if (m_readsText && m_field->isSecret())
        hideWords();
    m_corrections->setEnabled(m_corrects && !(m_readsText && m_field->isSecret()));
    if (m_readsText && m_field->isActive())
        emit textFieldEntered();
}

// Layout

void PadArea::setPixelScale(qreal scale) {
    if (m_scale == scale)
        return;
    m_scale = scale;
    arrange();
}

void PadArea::setLettersHidden(bool hidden) {
    if (m_lettersHidden == hidden)
        return;
    m_lettersHidden = hidden;
    releaseAll();
    forgetText();
    arrange();
}

void PadArea::setSmall(bool small) {
    if (m_small == small)
        return;
    m_small = small;
    releaseAll();
    arrange();
}

void PadArea::setDigits(bool digits) {
    if (m_digits == digits)
        return;
    m_digits = digits;
    m_symbols = false;
    releaseAll();
    forgetText();
    arrange();
}

void PadArea::setHasActions(bool has) {
    if (m_hasActions == has)
        return;
    m_hasActions = has;
    releaseAll();
    arrange();
}

void PadArea::setHasStrip(bool has) {
    if (m_hasStrip == has)
        return;
    m_hasStrip = has;
    releaseAll();
    arrange();
}

void PadArea::setPanes(const QList<QRectF> &panes) {
    if (m_panes == panes)
        return;
    m_panes = panes;
    polish();
}

bool PadArea::isActive(int index, int) const {
    if (index < 0 || index >= m_slots.size())
        return false;
    const PadKey *key = m_slots.at(index).key;
    for (const auto &finger : m_fingers)
        if (finger.second.key == key)
            return true;
    return m_keyboard.isActive(key);
}

qreal PadArea::swipeOn(int index, int) const {
    qreal swipe = 0;
    if (index >= 0 && index < m_slots.size())
        for (const auto &finger : m_fingers)
            if (finger.second.key == m_slots.at(index).key)
                swipe = qMax(swipe, finger.second.swipe);
    return swipe;
}

void PadArea::setTyping(bool typing) {
    m_typingEnds.stop();
    if (m_typing == typing)
        return;
    m_typing = typing;
    emit typingChanged();
}

void PadArea::showPressed() {
    m_revision++;
    emit pressedChanged();
}

void PadArea::geometryChange(const QRectF &newGeometry, const QRectF &oldGeometry) {
    QQuickItem::geometryChange(newGeometry, oldGeometry);
    if (newGeometry.size() != oldGeometry.size())
        arrange();
}

void PadArea::itemChange(ItemChange change, const ItemChangeData &value) {
    if ((change == ItemVisibleHasChanged || change == ItemEnabledHasChanged) && !value.boolValue)
        releaseAll();
    QQuickItem::itemChange(change, value);
}

void PadArea::arrange() {
    const qreal u = unit();
    if (u <= 0 || !isComponentComplete())
        return;
    m_slots.clear();
    m_keyMaps.clear();

    const qreal gap = keyGap * u, edge = (m_small ? smallEdge : margin) * u;
    const QRectF area = QRectF(0, 0, width(), height()).adjusted(edge, edge, -edge, -edge);
    if (m_small) {
        m_trackpadBounds = QRectF();
        m_stripBounds = QRectF();
        m_lettersBounds = area.adjusted(0, smallLetters * u - edge, 0, 0);
        m_barBounds = QRectF(area.left(), smallTop * u, width() - smallRight * u - edge, (smallLetters - smallTop) * u - gap / 2);
        if (m_symbols)
            arrangeRow(PadLayout::smallSymbolRow(), std::exchange(m_barBounds, QRectF()), gap);
        arrangeRows(PadLayout::rows(m_symbols), m_lettersBounds, gap);
        finishArranging();
        return;
    }
    // Suggestions are above the letters, which stay where they are when the symbols are shown.
    // With a strip they are above the trackpad, and the letters are still at the same place.
    const auto &rows = m_digits ? PadLayout::digits() : PadLayout::rows(m_symbols);
    const qreal padHeight = area.height() * PadLayout::k_StripShare;
    const qreal rowHeight = (area.height() - padHeight - 2 * gap - gap * rows.size()) / (rows.size() + PadLayout::k_BarHeight);
    const qreal firstHeight = PadLayout::k_BarHeight * rowHeight;
    const QRectF first(area.left(), m_hasStrip ? area.top() : area.top() + padHeight + 2 * gap, area.width(), firstHeight);
    const QRectF strip(area.left(), m_hasStrip ? first.bottom() + gap : area.top(), area.width(), padHeight);
    const qreal left = arrangeColumns(PadLayout::stripLeft(), strip, gap);
    const auto actions = m_hasActions ? PadLayout::stripRight() : QList<QList<const PadKey *>>();
    const qreal rightWidth = actions.size() * (sideWidth * u + gap);
    arrangeColumns(actions, strip.adjusted(strip.width() - rightWidth + gap, 0, 0, 0), gap);
    m_trackpadBounds = strip.adjusted(left, 0, -rightWidth, 0);

    // The keys of the symbols take the strip's place.
    const auto *firstRow = m_lettersHidden ? nullptr : PadLayout::firstRow(m_symbols, true);
    m_stripBounds = m_hasStrip && !firstRow ? QRectF(0, 0, width(), stripHeight * u) : QRectF();
    m_lettersBounds = area.adjusted(0, strip.bottom() + 2 * gap - area.top(), 0, 0);
    m_barBounds = QRectF();
    if (!m_lettersHidden) {
        if (firstRow)
            arrangeRow(*firstRow, first, gap);
        else if (!m_digits)
            m_barBounds = m_hasStrip ? m_stripBounds.adjusted(stripSide * u, 0, -stripSide * u, 0) : first;
        arrangeRows(rows, m_hasStrip ? m_lettersBounds : m_lettersBounds.adjusted(0, first.height() + gap, 0, 0), gap);
    }
    // As large as what the light on it is worked out at.
    m_bend = Reflection::bend(QSize(96, qBound(8, qRound(96 * height() / width()), 240)), size() / u, topShare());
    finishArranging();
}

void PadArea::finishArranging() {
    const qreal u = unit();
    QHash<char, QRectF> letters;
    for (const Slot &slot : std::as_const(m_slots)) {
        const char c = slot.key->character(false);
        if (c >= 'a' && c <= 'z')
            letters.insert(c, QRectF(slot.bounds.topLeft() / u, slot.bounds.size() / u));
    }
    m_corrections->aim().place(letters);

    for (const Slot &slot : std::as_const(m_slots)) {
        QVariantMap map = toMap(slot.bounds);
        map["label"] = slot.key->label;
        map["shifted"] = slot.key->shiftedLabel;
        map["named"] = slot.key->isNamed();
        const PadKey *swiped = m_digits ? nullptr : slot.key->swiped;
        map["symbol"] = swiped ? swiped->label : QString();
        map["shiftedSymbol"] = swiped ? swiped->shiftedLabel : QString();
        m_keyMaps.append(map);
    }
    polish();
    emit arranged();
    showPressed();
    arrangeSuggestions();
}

void PadArea::updatePolish() {
    // The small one draws its keys itself.
    if (m_small)
        return;
    QList<GlassShape::Key> shapes;
    const auto add = [&](const QRectF &bounds, float strength, qreal radius) {
        shapes.append({QRectF(bounds.topLeft() * m_scale, bounds.size() * m_scale), strength, float(radius * m_scale)});
    };
    for (const Slot &slot : std::as_const(m_slots))
        add(slot.bounds, slot.key->isNamed() ? namedKeyStrength : keyStrength, keyRadius * unit());
    for (const QRectF &pane : std::as_const(m_panes))
        add(pane, namedKeyStrength, m_paneRadius);
    m_shape = GlassShape::render((size() * m_scale).toSize(), shapes, unit() * m_scale, true);
    emit shaped();
}

void PadArea::arrangeRows(const QList<QList<PadLayout::Cell>> &rows, QRectF area, qreal gap) {
    const qreal height = (area.height() - gap * (rows.size() - 1)) / rows.size();
    for (const auto &row : rows) {
        arrangeRow(row, QRectF(area.left(), area.top(), area.width(), height), gap);
        area.setTop(area.top() + height + gap);
    }
}

void PadArea::arrangeRow(const QList<PadLayout::Cell> &row, QRectF area, qreal gap) {
    qreal weights = 0;
    for (const PadLayout::Cell &cell : row)
        weights += cell.weight;
    const qreal perWeight = (area.width() - gap * (row.size() - 1)) / weights;
    qreal left = area.left();
    for (const PadLayout::Cell &cell : row) {
        const qreal width = perWeight * cell.weight;
        if (cell.key)
            m_slots.append({cell.key, QRectF(left, area.top(), width, area.height())});
        left += width + gap;
    }
}

qreal PadArea::arrangeColumns(const QList<QList<const PadKey *>> &columns, QRectF area, qreal gap) {
    const qreal width = sideWidth * unit();
    qreal left = area.left();
    for (const auto &column : columns) {
        const qreal height = (area.height() - gap * (column.size() - 1)) / column.size();
        qreal top = area.top();
        for (const PadKey *key : column) {
            m_slots.append({key, QRectF(left, top, width, height)});
            top += height + gap;
        }
        left += width + gap;
    }
    return left - area.left();
}

// Up to three suggestions share the bar, always at the same places.
void PadArea::arrangeSuggestions() {
    m_suggestions.clear();
    if (!m_barBounds.isEmpty() && !m_corrections->wasRefused()) {
        const qreal width = m_barBounds.width() / Corrections::k_MaxOffers;
        qreal left = m_barBounds.left();
        for (const QString &label : m_corrections->labels()) {
            QVariantMap map = toMap(QRectF(left, m_barBounds.top(), width, m_barBounds.height()));
            map["label"] = label;
            map["active"] = label == m_touchedSuggestion || label == m_corrections->waitingLabel();
            m_suggestions.append(map);
            left += width;
        }
    }
    m_hadWords |= m_wordsEnd.isActive() && (!m_suggestions.isEmpty() || refused());
    emit suggestionsChanged();
}

// The suggestion that this place in the bar belongs to, or -1.
int PadArea::suggestionAt(qreal x) const {
    const int at = (x - m_barBounds.left()) / m_barBounds.width() * Corrections::k_MaxOffers;
    return at < m_suggestions.size() ? at : -1;
}

// The nearest key, so that a touch in a gap still types.
const PadKey *PadArea::keyAt(QPointF at) const {
    if (m_lettersHidden && at.y() >= m_lettersBounds.top())
        return nullptr;
    const PadKey *nearest = nullptr;
    qreal best = std::numeric_limits<qreal>::max();
    for (const Slot &slot : m_slots) {
        const qreal away = distance(slot.bounds, at);
        if (away < best) {
            best = away;
            nearest = slot.key;
        }
    }
    // The bar above the digits stays empty.
    return m_digits && best > 2 * keyGap * unit() ? nullptr : nearest;
}

const PadKey *PadArea::aim(const PadKey *nearest, QPointF at) const {
    const char c = nearest->character(false);
    // A shortcut isn't a word.
    return c < 'a' || c > 'z' || m_keyboard.isShortcut() ? nearest
        : PadKey::get(QString(QLatin1Char(m_corrections->aim().choose(c, at / unit()))));
}

// Fingers

// The trackpad's distances are for a screen with 1080 lines.
QPoint PadArea::toTrackpad(QPointF at) const {
    return (at * 10.8 / unit()).toPoint();
}

void PadArea::touchEvent(QTouchEvent *event) {
    if (event->type() == QEvent::TouchCancel) {
        releaseAll();
        return;
    }
    const qint64 time = event->timestamp();
    for (const QEventPoint &point : event->points()) {
        if (point.state() == QEventPoint::Pressed)
            fingerDown(point.id(), point.position(), time);
        else if (point.state() == QEventPoint::Updated)
            fingerMoved(point.id(), point.position(), time);
        else if (point.state() == QEventPoint::Released)
            fingerUp(point.id(), point.position(), time);
    }
    event->accept();
}

// This also comes after the last finger is up, when a tapped Shift or the start
// of a drag has to stay.
void PadArea::touchUngrabEvent() {
    if (!m_down.isEmpty())
        releaseAll();
}

void PadArea::mousePressEvent(QMouseEvent *event) {
    fingerDown(mouseId, event->position(), event->timestamp());
}

void PadArea::mouseMoveEvent(QMouseEvent *event) {
    fingerMoved(mouseId, event->position(), event->timestamp());
}

void PadArea::mouseReleaseEvent(QMouseEvent *event) {
    fingerUp(mouseId, event->position(), event->timestamp());
}

void PadArea::mouseUngrabEvent() {
    if (!m_down.isEmpty())
        releaseAll();
}

void PadArea::fingerDown(int id, QPointF at, qint64 time) {
    if (const auto down = m_down.constFind(id); down != m_down.constEnd()) {
        // Qt delivers an event twice if one finger lands in it and another lifts.
        if (*down == time)
            return;
        fingerUp(id, at, time);
    }
    // Fast typing with overlapping thumbs keeps its order.
    typeWaiting();
    if (!m_touchedSuggestion.isEmpty()) {
        // Its finger may still be there, but it's done.
        if (m_slidingFinger == m_suggestionFinger)
            m_sliding.reset();
        useSuggestion(m_suggestionStart);
    }
    m_down.insert(id, time);
    // As far as the trackpad, as the nearest key could be Close.
    const bool onStrip = !m_stripBounds.isEmpty() && at.y() < m_trackpadBounds.top();
    if (onStrip) {
        if (m_sliding)
            return;
        m_sliding = Sliding{at, at.x(), 0, time, false, suggesting()};
        m_slidingFinger = id;
    }
    if (suggesting() && m_barBounds.contains(at)) {
        const int suggestion = suggestionAt(at.x());
        if (suggestion < 0)
            return;
        m_touchedSuggestion = m_suggestions.at(suggestion).toMap()["label"].toString();
        m_suggestionFinger = id;
        m_suggestionStart = at;
        arrangeSuggestions();
        return;
    }
    if (onStrip)
        return;
    if (m_trackpadBounds.contains(at)) {
        m_trackpad.fingerDown(id, toTrackpad(at), time);
        return;
    }

    // The handle is there.
    if (m_small && at.y() < smallTop * unit())
        return;
    const PadKey *nearest = keyAt(at);
    if (!nearest)
        return;
    const PadKey *key = aim(nearest, at);
    m_resting.insert(id, {at, at});
    if (key->kind == PadKey::Kind::Symbols) {
        m_symbols = !m_symbols;
        arrange();
        return;
    }

    // Like on phones, the next letter takes over from one that is still down.
    // Modifiers stay for it.
    for (auto it = m_fingers.begin(); it != m_fingers.end();) {
        const PadKey *other = it->second.key;
        const int finger = it->first;
        ++it;
        if (other == key || (other->kind == PadKey::Kind::Normal && key->kind == PadKey::Kind::Normal))
            letGo(finger);
    }

    Finger &finger = m_fingers[id] = Finger();
    finger.key = key;
    finger.nearest = nearest;
    finger.landed = at;
    finger.still = std::make_unique<QTimer>();
    finger.still->setSingleShot(true);
    finger.still->setInterval(key->character(false) ? stillMs : stillLongMs);
    // Queued, because it ends the timer too.
    connect(finger.still.get(), &QTimer::timeout, this, [this, id]() { letGo(id); }, Qt::QueuedConnection);
    for (auto &other : m_fingers)
        other.second.still->start();
    setTyping(true);
    // A shortcut such as Ctrl+C has nothing to wait for.
    if (key->swiped && !m_digits && !m_keyboard.isShortcut()) {
        finger.waiting = true;
        finger.hold = std::make_unique<QTimer>();
        finger.hold->setSingleShot(true);
        connect(finger.hold.get(), &QTimer::timeout, this, [this, id]() {
            Finger &finger = m_fingers.at(id);
            if (finger.swipe == 0)
                type(finger, finger.key);
        });
        finger.hold->start(holdMs);
    } else if (key->kind != PadKey::Kind::Action) {
        type(finger, key);
    }
    showPressed();
}

// Presses a key, which stays down as long as the finger does.
void PadArea::type(Finger &finger, const PadKey *key) {
    finger.waiting = false;
    if (finger.hold)
        finger.hold->stop();
    endLinger();
    const char c = key->character(false);
    if (key == finger.key && c >= 'a' && c <= 'z' && !m_keyboard.isShortcut())
        m_corrections->touched(c, finger.landed / unit());
    m_corrections->beforeKey(key);
    m_keyboard.press(key);
    finger.typed = key;
    m_corrections->keyPressed(key);
    if ((c || key->vk == 0x08) && !m_keyboard.isShortcut())
        showWords();
    if (key->kind == PadKey::Kind::Normal) {
        finger.held = std::make_unique<QTimer>();
        finger.held->setSingleShot(true);
        connect(finger.held.get(), &QTimer::timeout, this, [this, key]() { m_corrections->keyHeld(key); });
        finger.held->start(heldMs);
    }
}

void PadArea::typeWaiting(Finger &finger, qreal enough) {
    const bool symbol = finger.swipe >= enough;
    finger.swipe = symbol ? 1 : 0;
    type(finger, symbol ? finger.key->swiped : finger.key);
}

void PadArea::typeWaiting() {
    // There is at most one, because every finger that lands ends the wait of the one before.
    for (auto &finger : m_fingers)
        if (finger.second.waiting)
            typeWaiting(finger.second, 0.5);
}

void PadArea::follow(Finger &finger, QPointF at) {
    if (!finger.waiting)
        return;
    qreal swipe = 0;
    const qreal down = at.y() - finger.landed.y();
    for (const Slot &slot : std::as_const(m_slots)) {
        // Thumbs roll a little while they tap.
        if (slot.key == finger.key && down > std::abs(at.x() - finger.landed.x())) {
            const qreal far = swipeShare * slot.bounds.height(), start = far / 4;
            swipe = qBound(0.0, (down - start) / (far - start), 1.0);
        }
    }
    if (swipe != finger.swipe) {
        finger.swipe = swipe;
        // Nothing says which symbol is likely, so it's the one under the finger.
        if (swipe > 0)
            finger.key = finger.nearest;
        showPressed();
    }
}

void PadArea::endLinger() {
    m_lingerEnds.stop();
    if (!m_lingering)
        return;
    m_keyboard.release(std::exchange(m_lingering, nullptr));
    showPressed();
}

void PadArea::slide(QPointF at, qint64 time) {
    const QPointF way = at - m_sliding->landed;
    if (!m_sliding->slides) {
        if (std::abs(way.x()) < slideStart * unit() || std::abs(way.x()) < std::abs(way.y()))
            return;
        m_sliding->slides = true;
        m_touchedSuggestion.clear();
        // The windows are what counts now.
        hideWords();
        arrangeSuggestions();
    }
    // Smooth, because the panel isn't read evenly.
    if (time > m_sliding->time)
        m_sliding->speed = (m_sliding->speed + (at.x() - m_sliding->x) * 1000 / (time - m_sliding->time)) / 2;
    m_sliding->x = at.x();
    m_sliding->time = time;
    emit stripSlid(way.x());
}

void PadArea::endSlide(qint64 time) {
    const Sliding sliding = *std::exchange(m_sliding, std::nullopt);
    if (sliding.slides)
        emit stripLeft(time - sliding.time < restedMs ? sliding.speed : 0);
    else if (!sliding.onWords)
        emit stripTapped(sliding.landed.x());
}

void PadArea::fingerMoved(int id, QPointF at, qint64 time) {
    if (m_sliding && id == m_slidingFinger) {
        slide(at, time);
        return;
    }
    m_trackpad.fingerMoved(id, toTrackpad(at), time);
    const auto finger = m_fingers.find(id);
    const bool canSwipe = finger != m_fingers.end() && finger->second.waiting;
    const auto resting = m_resting.find(id);
    if (resting == m_resting.end() || resting->at == at) {
        if (canSwipe)
            follow(finger->second, at);
        return;
    }
    const QPointF way = at - resting->at;
    const bool swipes = canSwipe && way.y() > std::abs(way.x())
        && (finger->second.swipe > 0 || way.y() < swipeJump * unit());
    if (!swipes && QLineF(resting->at, at).length() > jump * unit()) {
        const QPointF before = resting->at;
        fingerUp(id, before, time);
        fingerDown(id, at, time);
        return;
    }
    if (finger != m_fingers.end()) {
        finger->second.still->start();
        follow(finger->second, at);
    }
    if (QLineF(resting->landed, at).length() > roll * unit())
        m_resting.erase(resting);
    else
        resting->at = at;
}

// The key goes up, even if the finger may still be there.
void PadArea::letGo(int id) {
    auto finger = m_fingers.find(id);
    if (finger == m_fingers.end())
        return;
    if (finger->second.waiting)
        typeWaiting(finger->second, 1);
    else if (finger->second.key->kind == PadKey::Kind::Modifier)
        typeWaiting(); // The letter landed while the modifier was down.
    const PadKey *typed = finger->second.typed;
    const bool isNew = finger->second.held && finger->second.held->remainingTime() > heldMs - lingerMs;
    m_fingers.erase(finger);
    if (m_fingers.empty())
        m_typingEnds.start();
    if (isNew) {
        endLinger();
        m_lingering = typed;
        m_lingerEnds.start();
    } else if (typed) {
        m_keyboard.release(typed);
    }
    showPressed();
}

void PadArea::fingerUp(int id, QPointF at, qint64 time) {
    m_down.remove(id);
    m_resting.remove(id);
    const bool suggests = !m_touchedSuggestion.isEmpty() && id == m_suggestionFinger;
    if (m_sliding && id == m_slidingFinger) {
        if (suggests)
            m_sliding.reset();
        else
            endSlide(time);
    }
    if (suggests) {
        useSuggestion(at);
        return;
    }
    if (m_trackpad.has(id)) {
        m_trackpad.fingerUp(id, time);
        return;
    }

    auto finger = m_fingers.find(id);
    if (finger == m_fingers.end())
        return;
    const PadKey *key = finger->second.key;
    follow(finger->second, at);
    letGo(id);
    if (key->kind == PadKey::Kind::Action)
        emit action(key->label);
}

// Takes where its finger is now.
void PadArea::useSuggestion(QPointF at) {
    const QString label = std::exchange(m_touchedSuggestion, QString());
    // Thumbs roll while they tap, so a swipe has to be longer than the bar is high.
    if (QLineF(m_suggestionStart, at).length() > m_barBounds.height())
        m_corrections->dismiss(label);
    else
        m_corrections->choose(label);
    showWords();
    arrangeSuggestions();
}

void PadArea::hideWords() {
    if (!m_wordsEnd.isActive())
        return;
    m_wordsEnd.stop();
    m_hadWords = false;
    emit suggestionsChanged();
}

void PadArea::showWords() {
    if (!m_hasStrip)
        return;
    m_wordsEnd.start();
    // There may be some already.
    arrangeSuggestions();
}

// Lets go of every key and mouse button, so that nothing stays down.
void PadArea::releaseAll() {
    m_down.clear();
    m_resting.clear();
    m_fingers.clear();
    endLinger();
    if (m_typing)
        m_typingEnds.start();
    m_keyboard.releaseAll();
    m_trackpad.cancel();
    if (const auto sliding = std::exchange(m_sliding, std::nullopt); sliding && sliding->slides)
        emit stripLeft(0);
    if (!m_touchedSuggestion.isEmpty()) {
        m_touchedSuggestion.clear();
        arrangeSuggestions();
    }
    showPressed();
}
