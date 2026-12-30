#include "corrections.h"
#include "padkeyboard.h"
#include "wordfixer.h"
#include "wordpredictor.h"

#include <utility>

// Fixes leave space for the word that is being typed, or for the next one
static constexpr int k_MaxFixes = 2, k_MaxFixesWhileTyping = 1;
// How far back a word can be, in characters. The cursor is moved there with the arrow keys.
static constexpr int k_Reach = 400;
// Programs need a moment to take in the last key before their text can be checked
static constexpr int k_CheckDelayMs = 200, k_SecondCheckDelayMs = 600;
// After this many times in a row, a program is taken not to tell this text at all, as in a terminal
static constexpr int k_LearningChecks = 5;
// They may not have finished with the last keys when a fix is chosen, so a no is checked again
static constexpr int k_ChoiceCheckDelayMs = 300;
// For putting in an apostrophe. The next word is on its way, so this is quicker, and tried more often.
static constexpr int k_ApostropheCheckDelayMs = 60, k_ApostropheChecks = 4, k_IdleCheckMs = 15;
// How many more words can be typed before an apostrophe can't be undone anymore
static constexpr int k_WordsToUndoApostrophe = 3;
static constexpr int k_RefusalShownMs = 2500;
// If a program doesn't tell its text, a touch on it may have moved the cursor, and only we don't know.
// So what was typed counts for a short time.
static constexpr int k_ForgetMs = 8000;

static QByteArray withoutMarks(const QByteArray& word)
{
    return word.toLower().replace("'", "");
}

Corrections::Corrections(PadKeyboard* keyboard, TypingMemory* memory, const QString& name, QObject* parent)
    : QObject(parent),
      m_Keyboard(keyboard),
      m_Memory(memory),
      m_Name(name),
      m_Learner(&m_Typed, memory)
{
    m_Worker.setMaxThreadCount(1);
    m_Aim.read(memory->landings(name));
    m_Aim.setLanguage([this](const QByteArray& letters) { return chancesOf(letters); });

    m_CheckTimer.setSingleShot(true);
    m_CheckTimer.setInterval(k_CheckDelayMs);
    connect(&m_CheckTimer, &QTimer::timeout, this, [this]() { checkOlderWords(true); });
    m_LearnTimer.setSingleShot(true);
    m_LearnTimer.setInterval(k_CheckDelayMs);
    connect(&m_LearnTimer, &QTimer::timeout, this, &Corrections::checkForLearning);
    m_RefusalTimer.setSingleShot(true);
    m_RefusalTimer.setInterval(k_RefusalShownMs);
    connect(&m_RefusalTimer, &QTimer::timeout, this, [this]() { showRefusal(false); });

    m_ForgetTimer.setSingleShot(true);
    m_ForgetTimer.setInterval(k_ForgetMs);
    connect(&m_ForgetTimer, &QTimer::timeout, this, [this]() {
        if (!m_TextCheck || m_TextCheck(QByteArray()) == CheckResult::Unknown) {
            forget();
        }
    });

    m_Worker.start([this]() {
        m_Memory->load();
        QMetaObject::invokeMethod(this, [this]() { update(); }, Qt::QueuedConnection);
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

void Corrections::beforeKey(const PadKey* key)
{
    const char c = key->character(m_Keyboard->isShiftActive());
    // No space belongs before these
    if (m_AddedSpace && c != 0 && QByteArray(".,!?;:)").contains(c) && !m_Keyboard->isShortcut() && m_Typed.endsWithSpace()) {
        const PadKey* backspace = PadKey::get("Bksp");
        m_Keyboard->type(backspace, false);
        m_Typed.onKey(backspace, false, false);
    }
    m_AddedSpace = false;
}

void Corrections::keyPressed(const PadKey* key)
{
    if (m_Enabled) {
        const bool deletes = key == PadKey::get("Bksp");
        const std::optional<TypedText::Word> before = m_Typed.wordAtCursor();
        m_Typed.onKey(key, m_Keyboard->isShiftDown(), m_Keyboard->isShortcut());
        m_ForgetTimer.start();
        if (deletes) {
            m_Aim.deleted();
        }
        const std::optional<TypedText::Word> now = m_Typed.wordAtCursor();
        if (m_Generation != m_Typed.generation() || !now || now->text.isEmpty()) {
            if (!deletes && before && !before->text.isEmpty()) {
                finishTaps(before->text);
            }
            // Otherwise nothing says what the touches were for
            m_Aim.takeWord();
        }
        update();
    }
}

void Corrections::touched(char letter, QPointF at)
{
    if (m_Enabled) {
        m_Aim.typed(letter, at);
    }
}

// A word is over. Its touches were right if it is one, and otherwise a fix may tell.
void Corrections::finishTaps(const QByteArray& word)
{
    const Aim::Taps taps = m_Aim.takeWord();
    m_UnclearTaps = {};
    if (taps.taps.isEmpty() || taps.letters() != withoutMarks(word)) {
        return;
    }
    if (m_Memory->isKnown(word)) {
        learnTaps(taps, word);
    }
    else {
        m_UnclearTaps = taps;
        m_UnclearWord = word;
    }
}

void Corrections::learnTaps(const Aim::Taps& taps, const QByteArray& meant)
{
    m_Aim.learn(taps, meant);
    m_Memory->keepLandings(m_Name, m_Aim.toJson());
}

void Corrections::forgetTaps()
{
    m_Aim.takeWord();
    m_UnclearTaps = {};
}

// How likely these letters are next, or nothing if that isn't known
std::vector<double> Corrections::chancesOf(const QByteArray& letters) const
{
    const std::optional<TypedText::Word> typing = m_Typed.wordAtCursor();
    const WordPredictor* predictor = m_Memory->predictor();
    if (!m_Enabled || !typing || predictor == nullptr) {
        return {};
    }
    return predictor->nextLetters(m_Typed.sentenceBefore(*typing), typing->text, letters);
}

void Corrections::keyHeld(const PadKey* key)
{
    forgetTaps();
    // Nobody tells how often it was repeated. Backspace may have stopped inside a word.
    m_Typed.reset(key->vk != 0x08);
    update();
}

void Corrections::forget()
{
    forgetTaps();
    m_Typed.reset(true);
    update();
}

void Corrections::dismiss(const QString& label)
{
    for (const Offer& offer : std::as_const(m_Offers)) {
        if (offer.label == label) {
            if (offer.completes) {
                return;
            }
            m_Accepted.insert(offer.word.text);
            m_Memory->accept(offer.word.text);
            if (m_Undo && m_Undo->label == label) {
                m_Undo.reset();
            }
            update();
            return;
        }
    }
}

Corrections::Offer Corrections::makeOffer(const TypedText::Word& word, const QByteArray& fix, bool last, int generation)
{
    // It has to be clear that this isn't the next word
    QString label = QString("%1 %2 %3").arg(QString::fromLatin1(word.text), QChar(0x2192), QString::fromLatin1(fix));
    return { label, word, fix, last, generation };
}

void Corrections::update()
{
    m_Learner.changed();
    if (m_Generation != m_Typed.generation()) {
        m_Generation = m_Typed.generation();
        m_LearningChecksFailed = 0;
        m_ConfirmedFrom = INT_MAX;
        m_UnclearTaps = {};
        m_Undo.reset();
        m_Waiting.reset();
    }
    planCheckForLearning();
    const QList<TypedText::Word> finished = m_Typed.finishedWords();
    if (m_Undo && (finished.size() < m_WordsAtUndo || finished.size() > m_WordsAtUndo + m_MoreWordsToUndo ||
                   !m_Typed.contains(m_Undo->word))) {
        m_Undo.reset();
    }

    const std::optional<TypedText::Word> typing = m_Typed.wordAtCursor();
    const int maxFixes = !typing || typing->text.isEmpty() ? k_MaxFixes : k_MaxFixesWhileTyping;
    if (!finished.isEmpty() && m_Typed.isLast(finished.first())) {
        startApostrophe(finished.first());
    }

    QList<Offer> found;
    if (m_Undo) {
        found.append(*m_Undo);
    }
    bool unconfirmed = false;
    for (const TypedText::Word& word : finished) {
        if (m_Typed.length() - word.start > k_Reach || found.size() >= maxFixes) {
            break;
        }
        if (m_Accepted.contains(word.text)) {
            continue;
        }
        const QList<QByteArray> fixes = fixesFor(word);
        if (m_Typed.isLast(word)) {
            if (m_Apostrophe && needsApostrophe(*m_Apostrophe) && !m_ApostropheFailed) {
                // On its way
                continue;
            }
            for (const QByteArray& fix : fixes) {
                if (found.size() < maxFixes) {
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

    if (typing && m_Enabled) {
        addWords(*typing, found);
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

void Corrections::addWords(const TypedText::Word& typing, QList<Offer>& found)
{
    const WordPredictor* predictor = m_Memory->predictor();
    if (predictor == nullptr) {
        return;
    }
    QList<QByteArray> likely = predictor->predict(m_Typed.sentenceBefore(typing), typing.text, k_MaxOffers - found.size());
    // No word goes on like this, so something else may have been meant
    if (likely.isEmpty()) {
        likely = fixesFor(typing);
    }
    for (const QByteArray& word : std::as_const(likely)) {
        if (found.size() < k_MaxOffers) {
            found.append({ QString::fromLatin1(word), typing, word, true, m_Generation, true });
        }
    }
}

QList<QByteArray> Corrections::fixesFor(const TypedText::Word& word)
{
    const std::optional<QList<QByteArray>> before = m_Typed.sentenceBefore(word);
    // Only the last two words before it matter
    const QByteArray key = before ? before->mid(qMax<qsizetype>(0, before->size() - 2)).join(' ') + ' ' + word.text : word.text;
    auto known = m_Fixes.constFind(key);
    if (known != m_Fixes.constEnd()) {
        return known.value();
    }

    m_Fixes.insert(key, {});
    m_Worker.start([this, before, key, text = word.text]() {
        const WordFixer* words = m_Memory->fixer();
        QList<QByteArray> found = words == nullptr ? QList<QByteArray>() : words->suggest(before, text, k_MaxOffers);
        if (!found.isEmpty()) {
            QMetaObject::invokeMethod(this, [this, key, found]() {
                m_Fixes.insert(key, found);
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
        if (m_Typed.length() - word.start <= k_Reach && !m_Accepted.contains(word.text) && !fixesFor(word).isEmpty()) {
            start = word.start;
        }
    }
    if (start == INT_MAX || !m_TextCheck) {
        return;
    }

    CheckResult result = check(start);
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

void Corrections::planCheckForLearning()
{
    if (!m_LearnTimer.isActive() && m_TextCheck && m_LearningChecksFailed < k_LearningChecks &&
            m_Learner.unseenFrom() >= 0) {
        m_LearnTimer.start();
    }
}

// Asks the program whether it has what was typed, so that it can be learned
void Corrections::checkForLearning()
{
    const int start = m_Learner.unseenFrom();
    if (start >= 0) {
        m_LearningChecksFailed = check(start) == CheckResult::Same ? 0 : m_LearningChecksFailed + 1;
        planCheckForLearning();
    }
}

Corrections::CheckResult Corrections::check(int start)
{
    const QByteArray text = m_Typed.from(start);
    const CheckResult result = m_TextCheck ? m_TextCheck(text) : CheckResult::Unknown;
    if (result == CheckResult::Same) {
        m_Learner.seen(start, text);
    }
    return result;
}

void Corrections::startApostrophe(const TypedText::Word& word)
{
    const QList<QByteArray> fixes = m_Accepted.contains(word.text) ? QList<QByteArray>() : fixesFor(word);
    if (!m_TextCheck || fixes.isEmpty() || !WordFixer::isOnlyApostrophe(word.text, fixes.first())) {
        return;
    }
    const Offer offer = makeOffer(word, fixes.first(), true, m_Generation);
    if (!(m_Apostrophe && m_Apostrophe->isSame(offer))) {
        m_Apostrophe = std::make_unique<Offer>(offer);
        m_ApostropheFailed = false;
        QTimer::singleShot(k_ApostropheCheckDelayMs, this, [this, offer]() { checkApostrophe(offer, 1); });
    }
}

// False once the word is finished with or something else is going on
bool Corrections::needsApostrophe(const Offer& offer) const
{
    return m_Apostrophe && m_Apostrophe->isSame(offer) && offer.generation == m_Generation && !m_Waiting &&
           !m_Accepted.contains(offer.word.text) && m_Typed.contains(offer.word) && m_Typed.isLast(offer.word);
}

void Corrections::checkApostrophe(const Offer& offer, int count)
{
    if (!needsApostrophe(offer) || !m_TextCheck) {
        return;
    }
    if (check(offer.word.start) == CheckResult::Same) {
        putApostrophe(offer);
    }
    else if (count < k_ApostropheChecks) {
        QTimer::singleShot(count * k_ApostropheCheckDelayMs, this, [this, offer, count]() { checkApostrophe(offer, count + 1); });
    }
    else {
        m_ApostropheFailed = true;
        update();
    }
}

// Waits until no key is down, because the word is typed again and a finger may be on Shift
void Corrections::putApostrophe(const Offer& offer)
{
    if (!needsApostrophe(offer)) {
        return;
    }
    if (m_Keyboard->isIdle()) {
        replace(offer);
        m_MoreWordsToUndo = k_WordsToUndoApostrophe;
    }
    else {
        QTimer::singleShot(k_IdleCheckMs, this, [this, offer]() { putApostrophe(offer); });
    }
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
        if (offer.completes && offer.word.end != m_Typed.length()) {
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
    const TypedText::Word word = m_Waiting->word;
    if (!m_Typed.contains(word) || (m_Waiting->completes && word.end != m_Typed.length())) {
        m_Waiting.reset();
        update();
        emit changed();
        return;
    }
    // Without a letter of the word, the one before it tells whether this is still the place
    const CheckResult result = check(word.text.isEmpty() ? m_Typed.startOfPart(word.start - 1) : word.start);
    const bool blind = result == CheckResult::Unknown && m_Waiting->last && m_Typed.isLast(word);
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
    if (offer.completes) {
        type(" ");
    }
    else if (stay) {
        type(after);
    }
    else {
        press(PadKey::get("Right"), after.size());
    }

    const bool undoes = m_Undo && m_Undo->label == offer.label;
    if (undoes) {
        m_Memory->undone(offer.fix);
    }
    if (offer.completes) {
        const Aim::Taps taps = m_Aim.takeWord();
        if (!taps.taps.isEmpty() && taps.letters() == withoutMarks(old)) {
            learnTaps(taps, offer.fix);
        }
    }
    else if (old == m_UnclearWord && !m_UnclearTaps.taps.isEmpty() && !undoes) {
        learnTaps(m_UnclearTaps, offer.fix);
    }
    m_UnclearTaps = {};
    m_Typed.replace(offer.word, offer.fix);
    m_Learner.replaced(offer.word);
    m_AddedSpace = offer.completes;
    if (offer.completes) {
        m_Typed.append(' ');
        update();
        return;
    }
    m_Accepted.insert(offer.fix);
    m_Undo = std::make_unique<Offer>(makeOffer({ offer.fix, offer.word.start, offer.word.start + (int)offer.fix.size() },
                                               old, stay, m_Generation));
    m_Undo->label = tr("Undo %1").arg(QString::fromLatin1(offer.fix));
    m_WordsAtUndo = m_Typed.finishedWords().size();
    m_MoreWordsToUndo = 0;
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
