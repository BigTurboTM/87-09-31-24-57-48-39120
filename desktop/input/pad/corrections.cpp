#include "corrections.h"
#include "padkeyboard.h"
#include "wordfixer.h"

#include <QDebug>
#include <QFile>

#include <utility>

static constexpr int k_MaxOffers = 3;
// How far back a word can be, in characters. The cursor is moved there with the arrow keys.
static constexpr int k_Reach = 400;
// Programs need a moment to take in the last key before their text can be checked
static constexpr int k_CheckDelayMs = 200, k_SecondCheckDelayMs = 600;
// They may not have finished with the last keys when a fix is chosen, so a no is checked again
static constexpr int k_ChoiceCheckDelayMs = 300;
static constexpr int k_RefusalShownMs = 2500;
// If a program doesn't tell its text, a touch on it may have moved the cursor, and only we don't know.
// So what was typed counts for a short time.
static constexpr int k_ForgetMs = 8000;

Corrections::Corrections(PadKeyboard* keyboard, const QString& words, QObject* parent)
    : QObject(parent),
      m_Keyboard(keyboard)
{
    m_Worker.setMaxThreadCount(1);

    m_CheckTimer.setSingleShot(true);
    m_CheckTimer.setInterval(k_CheckDelayMs);
    connect(&m_CheckTimer, &QTimer::timeout, this, [this]() { checkOlderWords(true); });
    m_RefusalTimer.setSingleShot(true);
    m_RefusalTimer.setInterval(k_RefusalShownMs);
    connect(&m_RefusalTimer, &QTimer::timeout, this, [this]() { showRefusal(false); });

    m_ForgetTimer.setSingleShot(true);
    m_ForgetTimer.setInterval(k_ForgetMs);
    connect(&m_ForgetTimer, &QTimer::timeout, this, [this]() {
        if (check(QByteArray()) == CheckResult::Unknown) {
            forget();
        }
    });

    m_Worker.start([this, words]() {
        QFile file(words);
        if (file.open(QIODevice::ReadOnly)) {
            m_Words = std::make_unique<WordFixer>(&file);
        }
        else {
            qWarning() << "No corrections, the words can't be read:" << file.errorString();
        }
    });
}

Corrections::~Corrections()
{
    // Its tasks use us
    m_Worker.waitForDone();
}

void Corrections::setTextCheck(const TextCheck& check)
{
    m_TextCheck = check;
}

void Corrections::setEnabled(bool enabled)
{
    m_Enabled = enabled;
    forget();
}

QStringList Corrections::labels() const
{
    QStringList labels;
    for (const Offer& offer : m_Offers) {
        labels.append(offer.label);
    }
    return labels;
}

QString Corrections::waitingLabel() const
{
    return m_Waiting ? m_Waiting->label : QString();
}

void Corrections::showRefusal(bool show)
{
    if (show) {
        m_RefusalTimer.start();
    }
    if (std::exchange(m_Refused, show) != show) {
        emit changed();
    }
}

void Corrections::keyPressed(const PadKey* key)
{
    if (m_Enabled) {
        m_Typed.onKey(key, m_Keyboard->isShiftDown(), m_Keyboard->isShortcut());
        m_ForgetTimer.start();
        update();
    }
}

void Corrections::keyHeld(const PadKey* key)
{
    // Nobody tells how often it was repeated. Backspace may have stopped inside a word.
    m_Typed.reset(key->vk != 0x08);
    update();
}

void Corrections::forget()
{
    m_Typed.reset(true);
    update();
}

void Corrections::dismiss(const QString& label)
{
    for (const Offer& offer : std::as_const(m_Offers)) {
        if (offer.label == label) {
            m_Accepted.insert(offer.word.text);
            update();
            return;
        }
    }
}

Corrections::Offer Corrections::makeOffer(const TypedText::Word& word, const QByteArray& fix, bool last, int generation)
{
    // For an older word, it has to be clear which one it is
    QString label = last ? QString::fromLatin1(fix)
                         : QString("%1 %2 %3").arg(QString::fromLatin1(word.text), QChar(0x2192), QString::fromLatin1(fix));
    return { label, word, fix, last, generation };
}

void Corrections::update()
{
    if (m_Generation != m_Typed.generation()) {
        m_Generation = m_Typed.generation();
        m_ConfirmedFrom = INT_MAX;
        m_Undo.reset();
        m_Waiting.reset();
    }
    const QList<TypedText::Word> finished = m_Typed.finishedWords();
    if (m_Undo && (finished.size() != m_WordsAtUndo || !m_Typed.contains(m_Undo->word))) {
        m_Undo.reset();
    }

    QList<Offer> found;
    if (m_Undo) {
        found.append(*m_Undo);
    }
    bool unconfirmed = false;
    for (const TypedText::Word& word : finished) {
        if (m_Typed.length() - word.start > k_Reach || found.size() == k_MaxOffers) {
            break;
        }
        if (m_Accepted.contains(word.text)) {
            continue;
        }
        const QList<QByteArray> fixes = fixesFor(word.text);
        if (m_Typed.isLast(word)) {
            for (const QByteArray& fix : fixes) {
                if (found.size() < k_MaxOffers) {
                    found.append(makeOffer(word, fix, true, m_Generation));
                }
            }
        }
        else if (!fixes.isEmpty()) {
            if (word.start >= m_ConfirmedFrom) {
                found.append(makeOffer(word, fixes.first(), false, m_Generation));
            }
            else {
                unconfirmed = true;
            }
        }
    }

    if (unconfirmed && m_TextCheck) {
        m_CheckTimer.start();
    }
    else {
        m_CheckTimer.stop();
    }

    QStringList before = labels();
    // The same words can be at other places now
    m_Offers = found;
    if (labels() != before) {
        emit changed();
    }
}

QList<QByteArray> Corrections::fixesFor(const QByteArray& word)
{
    auto known = m_Fixes.constFind(word);
    if (known != m_Fixes.constEnd()) {
        return known.value();
    }

    m_Fixes.insert(word, {});
    m_Worker.start([this, word]() {
        QList<QByteArray> found = m_Words ? m_Words->suggest(word, k_MaxOffers) : QList<QByteArray>();
        if (!found.isEmpty()) {
            QMetaObject::invokeMethod(this, [this, word, found]() {
                m_Fixes.insert(word, found);
                update();
            }, Qt::QueuedConnection);
        }
    });
    return {};
}

// Asks whether the text is still what was typed, as far back as there is something to fix
void Corrections::checkOlderWords(bool again)
{
    int start = INT_MAX;
    const QList<TypedText::Word> words = m_Typed.finishedWords();
    for (const TypedText::Word& word : words) {
        if (m_Typed.length() - word.start <= k_Reach && !m_Accepted.contains(word.text) && !fixesFor(word.text).isEmpty()) {
            start = word.start;
        }
    }
    if (start == INT_MAX || !m_TextCheck) {
        return;
    }

    CheckResult result = check(m_Typed.from(start));
    if (result == CheckResult::Same) {
        m_ConfirmedFrom = start;
        update();
    }
    else if (result == CheckResult::Different && again) {
        int generation = m_Generation, length = m_Typed.length();
        QTimer::singleShot(k_SecondCheckDelayMs, this, [=, this]() {
            if (generation == m_Generation && length == m_Typed.length()) {
                checkOlderWords(false);
            }
        });
    }
}

Corrections::CheckResult Corrections::check(const QByteArray& text) const
{
    return m_TextCheck ? m_TextCheck(text) : CheckResult::Unknown;
}

void Corrections::choose(const QString& label)
{
    for (const Offer& candidate : std::as_const(m_Offers)) {
        if (candidate.label != label) {
            continue;
        }
        // Making the fix changes the list
        Offer offer = candidate;
        if (offer.generation != m_Generation || !m_Typed.contains(offer.word)) {
            return;
        }
        if (!m_Waiting) {
            m_Waiting = std::make_unique<Offer>(offer);
            emit changed();
            checkAndReplace(true);
        }
        return;
    }
}

void Corrections::checkAndReplace(bool again)
{
    // Something may have been typed or clicked while we waited
    if (!m_Typed.contains(m_Waiting->word)) {
        m_Waiting.reset();
        update();
        emit changed();
        return;
    }
    CheckResult result = check(m_Typed.from(m_Waiting->word.start));
    bool blind = result == CheckResult::Unknown && m_Waiting->last && m_Typed.isLast(m_Waiting->word);
    if (result == CheckResult::Same || blind) {
        Offer offer = *std::exchange(m_Waiting, nullptr);
        replace(offer);
        // The label isn't lit up anymore, even if the list is the same
        emit changed();
    }
    else if (again) {
        int generation = m_Generation;
        QTimer::singleShot(k_ChoiceCheckDelayMs, this, [=, this]() {
            if (m_Waiting && generation == m_Generation) {
                checkAndReplace(false);
            }
        });
    }
    else {
        // The text has changed, so what was typed here is no longer right
        m_Typed.reset(false);
        update();
        showRefusal(true);
    }
}

void Corrections::replace(const Offer& offer)
{
    const QByteArray& old = offer.word.text;
    int same = 0;
    while (same < old.size() && same < offer.fix.size() && old.at(same) == offer.fix.at(same)) {
        same++;
    }
    QByteArray after = m_Typed.from(offer.word.end);
    bool stay = m_Typed.isLast(offer.word);

    const PadKey* backspace = PadKey::get("Bksp");
    m_Keyboard->releaseAll();
    // What comes after the last word is short, and typing it again works in every program
    press(backspace, stay ? after.size() : 0);
    press(PadKey::get("Left"), stay ? 0 : after.size());
    press(backspace, old.size() - same);
    type(offer.fix.mid(same));
    if (stay) {
        type(after);
    }
    else {
        press(PadKey::get("Right"), after.size());
    }

    m_Typed.replace(offer.word, offer.fix);
    m_Accepted.insert(offer.fix);
    m_Undo = std::make_unique<Offer>(makeOffer({ offer.fix, offer.word.start, offer.word.start + (int)offer.fix.size() },
                                               old, stay, m_Generation));
    m_WordsAtUndo = m_Typed.finishedWords().size();
    update();
}

void Corrections::press(const PadKey* key, int times)
{
    for (int i = 0; i < times; i++) {
        m_Keyboard->type(key, false);
    }
}

void Corrections::type(const QByteArray& text)
{
    for (char c : text) {
        m_Keyboard->type(c);
    }
}
