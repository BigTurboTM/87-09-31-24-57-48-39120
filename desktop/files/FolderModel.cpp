#include "FolderModel.h"

#include <QCollator>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QDirIterator>
#include <QFileInfo>
#include <QLocale>
#include <QMimeDatabase>
#include <QPointer>
#include <QRegularExpression>
#include <QSet>
#include <QStandardPaths>
#include <QStorageInfo>
#include <QThreadPool>
#include <QUrl>
#include <QXmlStreamReader>
#include <algorithm>

namespace {
constexpr int recentFiles = 60;

QString standard(QStandardPaths::StandardLocation where) { return QStandardPaths::writableLocation(where); }

class Rules {
public:
    explicit Rules(const Look &look) : m_types(look.types), m_all(look.globs.isEmpty() && look.types.isEmpty()) {
        for (const QString &glob : look.globs)
            m_names += QRegularExpression::fromWildcard(glob, Qt::CaseInsensitive);
        m_all = m_all || look.globs.contains(QLatin1String("*")) || look.types.contains(QLatin1String("*/*"))
            || look.types.contains(QLatin1String("application/octet-stream"));
    }
    bool fit(const QString &name, const QMimeType &type) const {
        if (m_all) return true;
        if (std::any_of(m_names.cbegin(), m_names.cend(), [&](const auto &rule) { return rule.match(name).hasMatch(); })) return true;
        return std::any_of(m_types.cbegin(), m_types.cend(), [&](const QString &wanted) {
            // "image/*", or a type that others are a kind of, like text/plain.
            return wanted.endsWith(QLatin1String("/*")) ? type.name().startsWith(wanted.chopped(1)) : type.inherits(wanted);
        });
    }

private:
    QList<QRegularExpression> m_names;
    QStringList m_types;
    bool m_all;
};

// What a file manager drew earlier. Making one for a video takes a decoder.
QString drawn(const QFileInfo &file) {
    static const QString cache = standard(QStandardPaths::GenericCacheLocation) + QLatin1String("/thumbnails/");
    const QByteArray uri = QUrl::fromLocalFile(file.absoluteFilePath()).toEncoded();
    const QString name = QString::fromLatin1(QCryptographicHash::hash(uri, QCryptographicHash::Md5).toHex()) + QLatin1String(".png");
    for (const char *size : {"x-large/", "large/", "normal/"}) {
        const QFileInfo thumbnail(cache + QLatin1String(size) + name);
        if (thumbnail.exists() && thumbnail.lastModified() >= file.lastModified()) return thumbnail.filePath();
    }
    return {};
}

Entry describe(const QFileInfo &file, const QMimeType &type) {
    Entry entry{file.fileName(), file.absoluteFilePath(), file.lastModified(), QStringLiteral("file"), {}};
    if (file.isDir()) {
        entry.kind = QStringLiteral("folder");
    } else if (type.name().startsWith(QLatin1String("image/"))) {
        entry.kind = QStringLiteral("picture");
        // A drawing can take very long.
        entry.thumbnail = type.name().startsWith(QLatin1String("image/svg")) ? drawn(file) : entry.path;
    } else if (type.name().startsWith(QLatin1String("video/"))) {
        entry.kind = QStringLiteral("video");
        entry.thumbnail = drawn(file);
    } else if (type.name().startsWith(QLatin1String("audio/"))) {
        entry.kind = QStringLiteral("sound");
    }
    if (!entry.thumbnail.isEmpty()) entry.thumbnail = QString::fromLatin1(QUrl::fromLocalFile(entry.thumbnail).toEncoded());
    return entry;
}

// The files that programs say were used, and when.
QHash<QString, QDateTime> used() {
    QHash<QString, QDateTime> found;
    QFile list(standard(QStandardPaths::GenericDataLocation) + QLatin1String("/recently-used.xbel"));
    if (!list.open(QIODevice::ReadOnly)) return found;
    QXmlStreamReader xml(&list);
    while (!xml.atEnd()) {
        if (xml.readNext() != QXmlStreamReader::StartElement || xml.name() != QLatin1String("bookmark")) continue;
        const QUrl url(xml.attributes().value(QLatin1String("href")).toString());
        const QDateTime when = std::max(QDateTime::fromString(xml.attributes().value(QLatin1String("modified")).toString(), Qt::ISODate),
            QDateTime::fromString(xml.attributes().value(QLatin1String("visited")).toString(), Qt::ISODate));
        if (url.isLocalFile() && when.isValid()) found.insert(url.toLocalFile(), when);
    }
    return found;
}

QList<Entry> recent(const Look &look) {
    QMimeDatabase types;
    const Rules rules(look);
    QHash<QString, QDateTime> files = used();
    // Most programs don't say so. These get what was downloaded, taken or written last.
    QStringList folders;
    for (const auto where : {QStandardPaths::DownloadLocation, QStandardPaths::PicturesLocation, QStandardPaths::DocumentsLocation, QStandardPaths::MoviesLocation})
        if (const QString path = standard(where); path != QDir::homePath()) folders += path;
    folders += standard(QStandardPaths::PicturesLocation) + QLatin1String("/Screenshots");
    for (const QString &folder : std::as_const(folders)) {
        for (const QFileInfo &file : QDir(folder).entryInfoList(QDir::Files)) {
            QDateTime &when = files[file.absoluteFilePath()];
            when = when.isValid() ? std::max(when, file.lastModified()) : file.lastModified();
        }
    }
    QList<std::pair<QDateTime, QString>> order;
    for (auto file = files.cbegin(); file != files.cend(); ++file) order += {file.value(), file.key()};
    std::sort(order.begin(), order.end(), std::greater<>());

    QList<Entry> found;
    QSet<QString> seen;
    for (const auto &[when, path] : std::as_const(order)) {
        QFileInfo file(path);
        // Where they are, to save something beside them.
        if (!file.isFile()) continue;
        if (look.foldersOnly) file = QFileInfo(file.absolutePath());
        if (seen.contains(file.absoluteFilePath())) continue;
        seen.insert(file.absoluteFilePath());
        const bool secret = file.absoluteFilePath().contains(QLatin1String("/."));
        if (secret && !look.hidden) continue;
        const QMimeType type = types.mimeTypeForFile(file, QMimeDatabase::MatchExtension);
        if (!look.foldersOnly && !rules.fit(file.fileName(), type)) continue;
        found += describe(file, type);
        found.last().changed = when;
        if (found.size() == recentFiles) break;
    }
    return found;
}
}

QList<Entry> FolderModel::read(const Look &look) {
    if (look.folder.isEmpty()) return recent(look);
    QMimeDatabase types;
    const Rules rules(look);
    QList<Entry> folders, files;
    QDir::Filters what = QDir::Dirs | QDir::NoDotAndDotDot;
    if (!look.foldersOnly) what |= QDir::Files;
    if (look.hidden) what |= QDir::Hidden;
    QDirIterator all(look.folder, what);
    while (all.hasNext()) {
        const QFileInfo file = all.nextFileInfo();
        if (file.isDir()) {
            folders += describe(file, {});
            continue;
        }
        const QMimeType type = types.mimeTypeForFile(file, QMimeDatabase::MatchExtension);
        if (rules.fit(file.fileName(), type)) files += describe(file, type);
    }
    QCollator names{QLocale(QLocale::English)};
    names.setNumericMode(true);
    names.setCaseSensitivity(Qt::CaseInsensitive);
    std::sort(folders.begin(), folders.end(), [&](const Entry &a, const Entry &b) { return names.compare(a.name, b.name) < 0; });
    // The newest file is most often the one that is looked for.
    std::sort(files.begin(), files.end(), [&](const Entry &a, const Entry &b) {
        return a.changed != b.changed ? a.changed > b.changed : names.compare(a.name, b.name) < 0;
    });
    return folders + files;
}

FolderModel::FolderModel(QObject *parent) : QAbstractListModel(parent) {
    m_soon.setSingleShot(true);
    m_soon.setInterval(0);
    connect(&m_soon, &QTimer::timeout, this, [this] { start(false); });
    m_later.setSingleShot(true);
    m_later.setInterval(300);
    connect(&m_later, &QTimer::timeout, this, [this] { start(true); });
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, [this] { if (!m_later.isActive()) m_later.start(); });
    m_soon.start();
}

void FolderModel::start(bool again) {
    if (!again) {
        // Never what was in the folder before.
        beginResetModel();
        m_all.clear();
        m_shown.clear();
        m_ready = false;
        endResetModel();
        emit listed();
        if (!m_watcher.directories().isEmpty()) m_watcher.removePaths(m_watcher.directories());
        if (!m_look.folder.isEmpty()) m_watcher.addPath(m_look.folder);
    }
    const int turn = ++*m_turn;
    QThreadPool::globalInstance()->start([self = QPointer(this), look = m_look, turn, latest = m_turn] {
        if (*latest != turn) return;
        const auto entries = read(look);
        const bool writable = !look.folder.isEmpty() && QFileInfo(look.folder).isWritable();
        QMetaObject::invokeMethod(qApp, [self, look, entries, writable, turn, latest] {
            if (self && *latest == turn) self->show(look, entries, writable);
        });
    });
}

void FolderModel::show(const Look &look, const QList<Entry> &entries, bool writable) {
    if (m_ready && entries == m_all && writable == m_writable) return;
    m_all = entries;
    m_writable = writable;
    m_ready = true;
    const auto count = [&](const char *kind) {
        return std::count_if(entries.cbegin(), entries.cend(), [kind](const Entry &entry) { return entry.kind == QLatin1String(kind); });
    };
    // Recent things come from everywhere, so their names matter, unless only pictures are wanted.
    const bool wanted = subject(look.globs, look.types) == QLatin1String("image");
    m_pictures = (!look.folder.isEmpty() || wanted) && count("picture") * 2 > entries.size() - count("folder");
    filter();
}

void FolderModel::filter() {
    beginResetModel();
    m_shown = m_all;
    if (!m_search.isEmpty()) m_shown.removeIf([this](const Entry &entry) { return !entry.name.contains(m_search, Qt::CaseInsensitive); });
    endResetModel();
    emit listed();
}

void FolderModel::setSearch(const QString &search) {
    if (search == m_search) return;
    m_search = search;
    emit searchChanged();
    filter();
}

QHash<int, QByteArray> FolderModel::roleNames() const {
    return {{Qt::UserRole, "name"}, {Qt::UserRole + 1, "path"}, {Qt::UserRole + 2, "kind"}, {Qt::UserRole + 3, "thumbnail"}, {Qt::UserRole + 4, "day"}};
}

QVariant FolderModel::data(const QModelIndex &index, int role) const {
    if (index.row() < 0 || index.row() >= m_shown.size()) return {};
    const Entry &entry = m_shown[index.row()];
    switch (role - Qt::UserRole) {
    case 0: return entry.name;
    case 1: return entry.path;
    case 2: return entry.kind;
    case 3: return entry.thumbnail;
    case 4: return day(entry.changed, QDateTime::currentDateTime());
    default: return {};
    }
}

QVariantMap FolderModel::at(int row) const {
    if (row < 0 || row >= m_shown.size()) return {};
    return {{QStringLiteral("name"), m_shown[row].name}, {QStringLiteral("path"), m_shown[row].path}, {QStringLiteral("kind"), m_shown[row].kind}};
}

int FolderModel::indexOf(const QString &path) const {
    const auto found = std::find_if(m_shown.cbegin(), m_shown.cend(), [&](const Entry &entry) { return entry.path == path; });
    return found == m_shown.cend() ? -1 : int(found - m_shown.cbegin());
}

QString FolderModel::day(const QDateTime &when, const QDateTime &now) {
    if (!when.isValid()) return {};
    const QDate date = when.toLocalTime().date(), today = now.toLocalTime().date();
    if (date == today) return QStringLiteral("Today");
    if (date == today.addDays(-1)) return QStringLiteral("Yesterday");
    // The whole interface is in English.
    return QLocale(QLocale::English).toString(date, date.year() == today.year() ? QStringLiteral("MMM d") : QStringLiteral("MMM d, yyyy"));
}

QVariantList FolderModel::places() {
    QVariantList found;
    const auto add = [&found](const char *kind, const QString &name, const QString &path) {
        found += QVariantMap{{QStringLiteral("kind"), QLatin1String(kind)}, {QStringLiteral("name"), name}, {QStringLiteral("path"), path}};
    };
    add("home", QStringLiteral("Home"), QDir::homePath());
    const std::tuple<const char *, const char *, QStandardPaths::StandardLocation> folders[] = {
        {"downloads", "Downloads", QStandardPaths::DownloadLocation}, {"pictures", "Pictures", QStandardPaths::PicturesLocation},
        {"documents", "Documents", QStandardPaths::DocumentsLocation}, {"videos", "Videos", QStandardPaths::MoviesLocation}};
    for (const auto &[kind, name, where] : folders)
        if (const QString path = standard(where); path != QDir::homePath() && QFileInfo(path).isDir()) add(kind, QLatin1String(name), path);
    for (const QStorageInfo &drive : QStorageInfo::mountedVolumes()) {
        if (!drive.isReady() || !drive.rootPath().startsWith(QLatin1String("/run/media/"))) continue;
        const bool card = drive.device().startsWith("/dev/mmcblk");
        add(card ? "card" : "drive", !drive.name().isEmpty() ? drive.name() : card ? QStringLiteral("SD card") : QStringLiteral("Drive"), drive.rootPath());
    }
    return found;
}

QString FolderModel::subject(const QStringList &globs, const QStringList &types) {
    // Some write *.[jJ][pP][gG].
    static const QRegularExpression either(QStringLiteral("\\[(.)[^\\]]*\\]"));
    QStringList all = types;
    for (QString glob : globs)
        all += QMimeDatabase().mimeTypeForFile(glob.replace(either, QStringLiteral("\\1")).replace(QLatin1Char('*'), QLatin1Char('x')), QMimeDatabase::MatchExtension).name();
    for (const char *kind : {"image", "video", "audio"}) {
        const QString start = QLatin1String(kind) + QLatin1Char('/');
        // Lists of pictures often have a drawing program's own files too.
        if (4 * std::count_if(all.cbegin(), all.cend(), [&](const QString &type) { return type.startsWith(start); }) > 3 * all.size()) return QLatin1String(kind);
    }
    return {};
}

QString FolderModel::kindOf(const QString &path) {
    const QFileInfo file(path);
    return !file.exists() && !file.isSymLink() ? QString() : file.isDir() ? QStringLiteral("folder") : QStringLiteral("file");
}

QString FolderModel::makeFolder(const QString &parent, const QString &name) {
    const QDir folder(parent);
    return !name.contains(QLatin1Char('/')) && folder.mkdir(name) ? folder.filePath(name) : QString();
}

QStringList FolderModel::freePaths(const QString &folder, const QStringList &names) {
    QStringList found;
    for (const QString &name : names) {
        const auto dot = name.lastIndexOf(QLatin1Char('.'));
        const QString start = dot > 0 ? name.first(dot) : name, end = dot > 0 ? name.sliced(dot) : QString();
        QString path = folder + QLatin1Char('/') + name;
        for (int n = 2; found.contains(path) || !kindOf(path).isEmpty(); n++)
            path = QStringLiteral("%1/%2 %3%4").arg(folder, start, QString::number(n), end);
        found += path;
    }
    return found;
}
