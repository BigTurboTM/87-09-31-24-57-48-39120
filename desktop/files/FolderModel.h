#pragma once
#include <QAbstractListModel>
#include <QDateTime>
#include <QFileSystemWatcher>
#include <QQmlEngine>
#include <QTimer>
#include <QVariantMap>
#include <memory>

// One thing in a folder, as the picker shows it.
struct Entry {
    QString name;
    QString path;
    QDateTime changed;
    // "folder", "picture", "video", "sound" or "file".
    QString kind;
    // A picture of it, if there is one.
    QString thumbnail;
    bool operator==(const Entry &) const = default;
};

// What to read, and what to leave out.
struct Look {
    // Empty for the files that were used or changed last.
    QString folder;
    QStringList globs;
    QStringList types;
    bool foldersOnly = false;
    bool hidden = false;
};

// The folders and files of one folder, or the recent ones. They are read beside the
// shell, which stays smooth in a folder of thousands.
class FolderModel : public QAbstractListModel {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(QString folder READ folder WRITE setFolder NOTIFY asked)
    // As a filter of the portal has them. Without any, all files show.
    Q_PROPERTY(QStringList globs READ globs WRITE setGlobs NOTIFY asked)
    Q_PROPERTY(QStringList types READ types WRITE setTypes NOTIFY asked)
    Q_PROPERTY(bool foldersOnly READ foldersOnly WRITE setFoldersOnly NOTIFY asked)
    Q_PROPERTY(bool hidden READ hidden WRITE setHidden NOTIFY asked)
    // Only those with this in their name.
    Q_PROPERTY(QString search READ search WRITE setSearch NOTIFY searchChanged)
    Q_PROPERTY(int count READ count NOTIFY listed)
    // False until the folder has been read.
    Q_PROPERTY(bool ready READ ready NOTIFY listed)
    // Most of the files are pictures, so names say less than the pictures.
    Q_PROPERTY(bool pictures READ pictures NOTIFY listed)
    // Something can be saved there.
    Q_PROPERTY(bool writable READ writable NOTIFY listed)
public:
    explicit FolderModel(QObject *parent = nullptr);

    QString folder() const { return m_look.folder; }
    void setFolder(const QString &folder) { set(m_look.folder, folder); }
    QStringList globs() const { return m_look.globs; }
    void setGlobs(const QStringList &globs) { set(m_look.globs, globs); }
    QStringList types() const { return m_look.types; }
    void setTypes(const QStringList &types) { set(m_look.types, types); }
    bool foldersOnly() const { return m_look.foldersOnly; }
    void setFoldersOnly(bool only) { set(m_look.foldersOnly, only); }
    bool hidden() const { return m_look.hidden; }
    void setHidden(bool hidden) { set(m_look.hidden, hidden); }
    QString search() const { return m_search; }
    void setSearch(const QString &search);
    int count() const { return int(m_shown.size()); }
    bool ready() const { return m_ready; }
    bool pictures() const { return m_pictures; }
    bool writable() const { return m_writable; }

    int rowCount(const QModelIndex &parent = {}) const override { return parent.isValid() ? 0 : count(); }
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    // {name, path, kind} of a row, or nothing.
    Q_INVOKABLE QVariantMap at(int row) const;
    Q_INVOKABLE int indexOf(const QString &path) const;

    // Home and the folders in it that everybody has, then cards and drives: {kind, name, path}.
    Q_INVOKABLE static QVariantList places();
    // "image", "video" or "audio" if a filter is about those.
    Q_INVOKABLE static QString subject(const QStringList &globs, const QStringList &types);
    // "", "folder" or "file".
    Q_INVOKABLE static QString kindOf(const QString &path);
    // The path of the new folder, or nothing.
    Q_INVOKABLE static QString makeFolder(const QString &parent, const QString &name);
    // Paths there that are still free: "Name 2.txt" if "Name.txt" is taken.
    Q_INVOKABLE static QStringList freePaths(const QString &folder, const QStringList &names);

    static QList<Entry> read(const Look &look);
    static QString day(const QDateTime &when, const QDateTime &now);

signals:
    void asked();
    void searchChanged();
    void listed();

private:
    template<typename T> void set(T &member, const T &value) {
        if (member == value) return;
        member = value;
        emit asked();
        m_soon.start();
    }
    void start(bool again);
    void show(const Look &look, const QList<Entry> &entries, bool writable);
    void filter();

    Look m_look;
    QString m_search;
    QList<Entry> m_all;
    QList<Entry> m_shown;
    bool m_ready = false;
    bool m_pictures = false;
    bool m_writable = false;
    // Several properties change at once.
    QTimer m_soon;
    // Many files arrive at once.
    QTimer m_later;
    QFileSystemWatcher m_watcher;
    // Counts up, so that an old answer can be told from the last one.
    std::shared_ptr<std::atomic<int>> m_turn = std::make_shared<std::atomic<int>>(0);
};
