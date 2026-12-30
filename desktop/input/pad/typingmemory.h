#pragma once

#include "learnedwords.h"
#include "textlearner.h"

#include <QJsonObject>
#include <QMutex>
#include <QObject>
#include <QThreadPool>
#include <QTimer>

#include <atomic>
#include <memory>

class WordFixer;
class WordModel;
class WordPredictor;

// What this device knows about words: the dictionary, which words follow each other in English, and what
// its user has typed. The latter is kept in a file, and deleting that forgets it.
class TypingMemory : public QObject, public TextLearner::Memory
{
    Q_OBJECT

public:
    // Takes the dictionary, word-model-en.bin and the file for the learned words
    TypingMemory(const QString& words, const QString& model, const QString& file, QObject* parent = nullptr);
    ~TypingMemory() override;

    // The one that every keyboard with this file uses, so that they know the same words
    static std::shared_ptr<TypingMemory> shared(const QString& words, const QString& model, const QString& file);

    // Takes a moment the first time. Can be called on any thread.
    void load();
    // These are null until load is done
    const WordFixer* fixer() const { return m_Loaded ? m_Fixer.get() : nullptr; }
    const WordPredictor* predictor() const { return m_Loaded ? m_Predictor.get() : nullptr; }

    void learn(const std::optional<QList<QByteArray>>& before, const QByteArray& word) override;
    // A word is right the way it is, although it looked like a mistake
    void accept(const QByteArray& word);
    // A fix was taken back, and this is the word again
    void undone(const QByteArray& word);

    // Whether nothing looks like a mistake in this word
    bool isKnown(const QByteArray& word) const;

    // What Aim has learned about a keyboard with this name. It is kept in another file beside the words.
    QJsonObject landings(const QString& name) const { return m_Landings[name].toObject(); }
    void keepLandings(const QString& name, const QJsonObject& landings);

    // Writes the files now if it's due
    void saveChanges();

private:
    void saveSoon();
    void startSaving();
    void save(const QJsonObject& landings);

    const QString m_WordsFile, m_ModelFile, m_File, m_LandingsFile;
    std::atomic_bool m_Loaded { false };
    // Only used by whoever loads or saves
    bool m_HasFile = false;
    QMutex m_LoadMutex;

    std::unique_ptr<WordFixer> m_Fixer;
    std::unique_ptr<WordModel> m_Model;
    std::unique_ptr<LearnedWords> m_Learned;
    std::unique_ptr<WordPredictor> m_Predictor;

    QJsonObject m_Landings;

    QTimer m_SaveTimer;
    // One thread, for the files
    QThreadPool m_Worker;
};
