#include "typingmemory.h"
#include "wordfixer.h"
#include "wordmodel.h"
#include "wordpredictor.h"

#include <QDebug>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QMutexLocker>
#include <QSaveFile>

static constexpr int k_SaveDelayMs = 5000;

TypingMemory::TypingMemory(const QString& words, const QString& model, const QString& file, QObject* parent)
    : QObject(parent),
      m_WordsFile(words),
      m_ModelFile(model),
      m_File(file)
{
    m_Worker.setMaxThreadCount(1);
    m_SaveTimer.setSingleShot(true);
    m_SaveTimer.setInterval(k_SaveDelayMs);
    connect(&m_SaveTimer, &QTimer::timeout, this, [this]() {
        m_Worker.start([this]() { save(); });
    });
}

TypingMemory::~TypingMemory()
{
    m_Worker.waitForDone();
    saveChanges();
}

void TypingMemory::load()
{
    QMutexLocker lock(&m_LoadMutex);
    if (m_Loaded) {
        return;
    }
    QFile words(m_WordsFile), model(m_ModelFile);
    if (!words.open(QIODevice::ReadOnly) || !model.open(QIODevice::ReadOnly)) {
        qWarning() << "No suggestions, the words can't be read:" << words.errorString() << model.errorString();
        return;
    }
    m_Fixer = std::make_unique<WordFixer>(&words);
    m_Model = std::make_unique<WordModel>(model.readAll());
    m_Learned = std::make_unique<LearnedWords>([this](const QByteArray& word) { return m_Fixer->isInDictionary(word); });
    QFile saved(m_File);
    m_HasFile = saved.exists();
    if (m_HasFile && !(saved.open(QIODevice::ReadOnly) && m_Learned->load(saved.readAll()))) {
        qWarning() << "The learned words can't be read";
    }
    m_Predictor = std::make_unique<WordPredictor>(m_Model.get(), m_Learned.get());
    m_Fixer->setContext(m_Learned.get(), m_Predictor.get());
    m_Loaded = true;
}

void TypingMemory::learn(const std::optional<QList<QByteArray>>& before, const QByteArray& word)
{
    if (m_Loaded) {
        m_Learned->learn(before, word);
        saveSoon();
    }
}

void TypingMemory::accept(const QByteArray& word)
{
    if (m_Loaded) {
        m_Learned->accept(word);
        saveSoon();
    }
}

void TypingMemory::undone(const QByteArray& word)
{
    if (m_Loaded) {
        m_Learned->undone(word);
        saveSoon();
    }
}

void TypingMemory::saveSoon()
{
    if (!m_SaveTimer.isActive()) {
        m_SaveTimer.start();
    }
}

void TypingMemory::saveChanges()
{
    if (m_SaveTimer.isActive()) {
        m_SaveTimer.stop();
        m_Worker.start([this]() { save(); });
    }
    m_Worker.waitForDone();
}

void TypingMemory::save()
{
    if (m_HasFile && !QFile::exists(m_File)) {
        m_Learned->forget();
    }
    QDir().mkpath(QFileInfo(m_File).path());
    QSaveFile file(m_File);
    bool saved = file.open(QIODevice::WriteOnly);
    if (saved) {
        // Nobody else on this device needs to know what was typed
        file.setPermissions(QFile::ReadOwner | QFile::WriteOwner);
        file.write(m_Learned->save());
        saved = file.commit();
        m_HasFile = m_HasFile || saved;
    }
    if (!saved) {
        qWarning() << "The learned words can't be saved:" << file.errorString();
    }
}
