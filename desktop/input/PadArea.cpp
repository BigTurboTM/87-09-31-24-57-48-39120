#include "PadArea.h"
#include "pad/glassshape.h"

#include <QFontMetricsF>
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
// In units, like all sizes here.
constexpr qreal margin = 1.8, keyGap = 1, sideWidth = 13, keyRadius = 2.1, suggestionText = 4.4;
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

PadArea::PadArea(QQuickItem *parent) : QQuickItem(parent), m_keyboard(this), m_trackpad(this) {
    setAcceptTouchEvents(true);
    setAcceptedMouseButtons(Qt::LeftButton);
    m_typingEnds.setSingleShot(true);
    m_typingEnds.setInterval(typingMs);
    connect(&m_typingEnds, &QTimer::timeout, this, [this]() { setTyping(false); });
}

PadArea::~PadArea() {
    releaseAll();
}

void PadArea::componentComplete() {
    m_corrections = std::make_unique<Corrections>(&m_keyboard, m_words);
    m_corrections->setTextCheck([this](const QByteArray &text) {
        using Result = Corrections::CheckResult;
        return !m_field.isKnown() ? Result::Unknown : m_field.before().endsWith(text) ? Result::Same : Result::Different;
    });
    connect(m_corrections.get(), &Corrections::changed, this, &PadArea::arrangeSuggestions);
    connect(&m_field, &TextField::entered, this, [this]() { m_corrections->setEnabled(m_corrects && !m_field.isSecret()); });
    m_corrections->setEnabled(m_corrects);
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
        m_corrections->setEnabled(m_corrects && !m_field.isSecret());
}

void PadArea::setReadsText(bool reads) {
    m_readsText = reads;
    m_field.setWatching(reads);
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

void PadArea::setHasActions(bool has) {
    if (m_hasActions == has)
        return;
    m_hasActions = has;
    releaseAll();
    arrange();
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

    const qreal gap = keyGap * u, edge = margin * u;
    const QRectF area = QRectF(0, 0, width(), height()).adjusted(edge, edge, -edge, -edge);
    const QRectF strip(area.left(), area.top(), area.width(), area.height() * PadLayout::k_StripShare);
    const qreal left = arrangeColumns(PadLayout::stripLeft(), strip, gap);
    const auto actions = m_hasActions ? PadLayout::stripRight() : QList<QList<const PadKey *>>();
    const qreal rightWidth = actions.size() * (sideWidth * u + gap);
    arrangeColumns(actions, strip.adjusted(strip.width() - rightWidth + gap, 0, 0, 0), gap);
    m_trackpadBounds = strip.adjusted(left, 0, -rightWidth, 0);

    m_lettersBounds = area.adjusted(0, strip.height() + 2 * gap, 0, 0);
    if (!m_lettersHidden) {
        const auto &rows = PadLayout::rows(m_symbols);
        qreal top = m_lettersBounds.top();
        const qreal rowHeight = (m_lettersBounds.height() - gap * (rows.size() - 1)) / rows.size();
        for (const auto &row : rows) {
            arrangeRow(row, QRectF(area.left(), top, area.width(), rowHeight), gap);
            top += rowHeight + gap;
        }
    }

    QList<GlassShape::Key> shapes;
    for (const Slot &slot : std::as_const(m_slots)) {
        QVariantMap map = toMap(slot.bounds);
        map["label"] = slot.key->label;
        map["shifted"] = slot.key->shiftedLabel;
        map["named"] = slot.key->isNamed();
        m_keyMaps.append(map);
        shapes.append({QRectF(slot.bounds.topLeft() * m_scale, slot.bounds.size() * m_scale),
                       slot.key->isNamed() ? namedKeyStrength : keyStrength});
    }
    m_shape = GlassShape::render((size() * m_scale).toSize(), shapes, u * m_scale, keyRadius * u * m_scale, true);

    emit arranged();
    showPressed();
    arrangeSuggestions();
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

// Suggestions lie over the lower edge of the trackpad, so that nothing moves when they appear.
void PadArea::arrangeSuggestions() {
    m_suggestions.clear();
    const QStringList labels = m_corrections->labels();
    if (!labels.isEmpty() && !m_trackpadBounds.isEmpty()) {
        const qreal u = unit(), gap = 1.5 * u;
        const qreal height = qMin(11 * u, m_trackpadBounds.height() * 0.55);
        const qreal bottom = m_trackpadBounds.bottom() - gap;
        qreal left = m_trackpadBounds.left() + gap;
        // At least as wide as a third, so that a single one is easy to hit.
        const qreal narrowest = (m_trackpadBounds.width() - 4 * gap) / 3;
        QFont font = m_suggestionFont;
        font.setPixelSize(qMax(1, qRound(suggestionText * u)));
        const QFontMetricsF metrics(font);
        for (const QString &label : labels) {
            const qreal width = qMax(narrowest, metrics.horizontalAdvance(label) + 6 * u);
            if (left + width > m_trackpadBounds.right() - gap / 2 && !m_suggestions.isEmpty())
                break;
            const qreal right = qMin(left + width, m_trackpadBounds.right() - gap);
            QVariantMap map = toMap(QRectF(left, bottom - height, right - left, height));
            map["label"] = label;
            map["active"] = label == m_touchedSuggestion || label == m_corrections->waitingLabel();
            m_suggestions.append(map);
            left = right + gap;
        }
    }
    emit suggestionsChanged();
}

// The suggestion at a point, which can be a little outside of it, or -1.
int PadArea::suggestionAt(QPointF at) const {
    int nearest = -1;
    qreal best = std::numeric_limits<qreal>::max();
    for (int i = 0; i < m_suggestions.size(); i++) {
        const QVariantMap map = m_suggestions.at(i).toMap();
        const QRectF bounds(map["x"].toReal(), map["y"].toReal(), map["width"].toReal(), map["height"].toReal());
        const qreal away = distance(bounds, at);
        if (away <= bounds.height() / 2 && at.y() <= m_trackpadBounds.bottom() && m_trackpadBounds.contains(at) && away < best) {
            best = away;
            nearest = i;
        }
    }
    return nearest;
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
    return nearest;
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
    m_down.insert(id, time);
    const int suggestion = m_touchedSuggestion.isEmpty() ? suggestionAt(at) : -1;
    if (suggestion >= 0) {
        m_touchedSuggestion = m_suggestions.at(suggestion).toMap()["label"].toString();
        m_suggestionFinger = id;
        m_suggestionStart = at;
        arrangeSuggestions();
        return;
    }
    if (m_trackpadBounds.contains(at)) {
        m_trackpad.fingerDown(id, toTrackpad(at), time);
        return;
    }

    const PadKey *key = keyAt(at);
    if (!key)
        return;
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

    Finger finger{key, nullptr, std::make_unique<QTimer>()};
    finger.still->setSingleShot(true);
    finger.still->setInterval(key->character(false) ? stillMs : stillLongMs);
    // Queued, because it ends the timer too.
    connect(finger.still.get(), &QTimer::timeout, this, [this, id]() { letGo(id); }, Qt::QueuedConnection);
    finger.still->start();
    for (auto &other : m_fingers)
        other.second.still->start();
    setTyping(true);
    if (key->kind != PadKey::Kind::Action) {
        // Type as the finger lands, so that fast typing with overlapping thumbs keeps its order.
        m_keyboard.press(key);
        m_corrections->keyPressed(key);
    }
    if (key->kind == PadKey::Kind::Normal) {
        finger.held = std::make_unique<QTimer>();
        finger.held->setSingleShot(true);
        connect(finger.held.get(), &QTimer::timeout, this, [this, key]() { m_corrections->keyHeld(key); });
        finger.held->start(heldMs);
    }
    m_fingers.insert_or_assign(id, std::move(finger));
    showPressed();
}

void PadArea::fingerMoved(int id, QPointF at, qint64 time) {
    m_trackpad.fingerMoved(id, toTrackpad(at), time);
    const auto resting = m_resting.find(id);
    if (resting == m_resting.end() || resting->at == at)
        return;
    if (QLineF(resting->at, at).length() > jump * unit()) {
        const QPointF before = resting->at;
        fingerUp(id, before, time);
        fingerDown(id, at, time);
        return;
    }
    if (auto finger = m_fingers.find(id); finger != m_fingers.end())
        finger->second.still->start();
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
    const PadKey *key = finger->second.key;
    m_fingers.erase(finger);
    if (m_fingers.empty())
        m_typingEnds.start();
    if (key->kind != PadKey::Kind::Action)
        m_keyboard.release(key);
    showPressed();
}

void PadArea::fingerUp(int id, QPointF at, qint64 time) {
    m_down.remove(id);
    m_resting.remove(id);
    if (!m_touchedSuggestion.isEmpty() && id == m_suggestionFinger) {
        const QString label = m_touchedSuggestion;
        // Thumbs roll while they tap, so a swipe has to be longer than one suggestion is high.
        const bool swiped = QLineF(m_suggestionStart, at).length() > qMin(11 * unit(), m_trackpadBounds.height() * 0.55);
        releaseAll();
        if (swiped)
            m_corrections->dismiss(label);
        else
            m_corrections->choose(label);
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
    letGo(id);
    if (key->kind == PadKey::Kind::Action)
        emit action(key->label);
}

// Lets go of every key and mouse button, so that nothing stays down.
void PadArea::releaseAll() {
    m_down.clear();
    m_resting.clear();
    m_fingers.clear();
    if (m_typing)
        m_typingEnds.start();
    m_keyboard.releaseAll();
    m_trackpad.cancel();
    if (!m_touchedSuggestion.isEmpty()) {
        m_touchedSuggestion.clear();
        arrangeSuggestions();
    }
    showPressed();
}
