#include "typingmemory.h"
#include "wordfixer.h"
#include "wordmodel.h"
#include "wordpredictor.h"

#include <QDebug>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QJsonDocument>
#include <QMutexLocker>
#include <QSaveFile>

static constexpr int k_SaveDelayMs = 5000;

TypingMemory::TypingMemory(const QString& words, const QString& model, const QString& file, QObject* parent)
    : QObject(parent),
      m_WordsFile(words),
      m_ModelFile(model),
      m_File(file),
      m_LandingsFile(QFileInfo(file).path() + "/thumbs.json")
{
    QFile landings(m_LandingsFile);
    if (landings.open(QIODevice::ReadOnly)) {
        m_Landings = QJsonDocument::fromJson(landings.readAll()).object();
    }
    m_Worker.setMaxThreadCount(1);
    m_SaveTimer.setSingleShot(true);
    m_SaveTimer.setInterval(k_SaveDelayMs);
    connect(&m_SaveTimer, &QTimer::timeout, this, &TypingMemory::startSaving);
}

std::shared_ptr<TypingMemory> TypingMemory::shared(const QString& words, const QString& model, const QString& file)
{
    static QHash<QString, std::weak_ptr<TypingMemory>> s_Memories;
    std::shared_ptr<TypingMemory> memory = s_Memories.value(file).lock();
    if (!memory) {
        memory = std::make_shared<TypingMemory>(words, model, file);
        s_Memories.insert(file, memory);
    }
    return memory;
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

bool TypingMemory::isKnown(const QByteArray& word) const
{
    return m_Loaded && m_Fixer->isKnown(word.toLower());
}

void TypingMemory::keepLandings(const QString& name, const QJsonObject& landings)
{
    m_Landings[name] = landings;
    saveSoon();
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
        startSaving();
    }
    m_Worker.waitForDone();
}

void TypingMemory::startSaving()
{
    m_Worker.start([this, landings = m_Landings]() { save(landings); });
}

static bool write(const QString& path, const QByteArray& data)
{
    QDir().mkpath(QFileInfo(path).path());
    QSaveFile file(path);
    bool saved = file.open(QIODevice::WriteOnly);
    if (saved) {
        // Nobody else on this device needs to know what was typed
        file.setPermissions(QFile::ReadOwner | QFile::WriteOwner);
        file.write(data);
        saved = file.commit();
    }
    if (!saved) {
        qWarning() << "What was learned can't be saved:" << file.errorString();
    }
    return saved;
}

void TypingMemory::save(const QJsonObject& landings)
{
    if (m_HasFile && !QFile::exists(m_File)) {
        m_Learned->forget();
    }
    m_HasFile = write(m_File, m_Learned->save()) || m_HasFile;
    write(m_LandingsFile, QJsonDocument(landings).toJson(QJsonDocument::Compact));
}
