#pragma once

#include "learnedwords.h"
#include "textlearner.h"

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

    // Writes the file now if it's due
    void saveChanges();

private:
    void saveSoon();
    void save();

    const QString m_WordsFile, m_ModelFile, m_File;
    std::atomic_bool m_Loaded { false };
    // Only used by whoever loads or saves
    bool m_HasFile = false;
    QMutex m_LoadMutex;

    std::unique_ptr<WordFixer> m_Fixer;
    std::unique_ptr<WordModel> m_Model;
    std::unique_ptr<LearnedWords> m_Learned;
    std::unique_ptr<WordPredictor> m_Predictor;

    QTimer m_SaveTimer;
    // One thread, for the file
    QThreadPool m_Worker;
};
