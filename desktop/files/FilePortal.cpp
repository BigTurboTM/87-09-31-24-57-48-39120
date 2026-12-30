#include "FilePortal.h"

#include <QDBusArgument>
#include <QDBusMetaType>
#include <QDBusServiceWatcher>
#include <QFile>
#include <QRegularExpression>
#include <QUrl>

namespace {
// A pattern (0) or a type (1), and what it is.
struct Rule {
    uint kind = 0;
    QString text;
};
struct Filter {
    QString name;
    QList<Rule> rules;
};
struct Option {
    QString id;
    QString label;
};
struct Choice {
    QString id;
    QString label;
    QList<Option> options;
    QString value;
};

template<typename... Members> QDBusArgument &write(QDBusArgument &to, const Members &...members) {
    to.beginStructure();
    (to << ... << members);
    to.endStructure();
    return to;
}
template<typename... Members> const QDBusArgument &read(const QDBusArgument &from, Members &...members) {
    from.beginStructure();
    (from >> ... >> members);
    from.endStructure();
    return from;
}
QDBusArgument &operator<<(QDBusArgument &to, const Rule &v) { return write(to, v.kind, v.text); }
const QDBusArgument &operator>>(const QDBusArgument &from, Rule &v) { return read(from, v.kind, v.text); }
QDBusArgument &operator<<(QDBusArgument &to, const Filter &v) { return write(to, v.name, v.rules); }
const QDBusArgument &operator>>(const QDBusArgument &from, Filter &v) { return read(from, v.name, v.rules); }
QDBusArgument &operator<<(QDBusArgument &to, const Option &v) { return write(to, v.id, v.label); }
const QDBusArgument &operator>>(const QDBusArgument &from, Option &v) { return read(from, v.id, v.label); }
QDBusArgument &operator<<(QDBusArgument &to, const Choice &v) { return write(to, v.id, v.label, v.options, v.value); }
const QDBusArgument &operator>>(const QDBusArgument &from, Choice &v) { return read(from, v.id, v.label, v.options, v.value); }
}
Q_DECLARE_METATYPE(Rule)
Q_DECLARE_METATYPE(Filter)
Q_DECLARE_METATYPE(Option)
Q_DECLARE_METATYPE(Choice)

namespace {
const QString chooser = QStringLiteral("org.freedesktop.impl.portal.FileChooser");
const QString asked = QStringLiteral("org.freedesktop.impl.portal.Request");

// Any program can send anything, so look at the type first.
template<typename T> T take(const QVariantMap &options, const char *key, const char *signature) {
    const QVariant value = options.value(QLatin1String(key));
    if (value.metaType() == QMetaType::fromType<T>()) return value.value<T>();
    if (value.metaType() != QMetaType::fromType<QDBusArgument>()) return {};
    const auto argument = value.value<QDBusArgument>();
    return argument.currentSignature() == QLatin1String(signature) ? qdbus_cast<T>(argument) : T();
}
// Paths and names come as bytes that end with a zero.
QString text(QByteArray bytes) {
    if (const auto end = bytes.indexOf('\0'); end >= 0) bytes.truncate(end);
    return QFile::decodeName(bytes);
}
QString plain(QString label) {
    // Some repeat the patterns, and GTK's mark a letter for the Alt key.
    static const QRegularExpression patterns(QStringLiteral("\\s*\\([^()]*\\*[^()]*\\)$"));
    const QString shorter = QString(label).remove(patterns);
    return shorter.isEmpty() ? label : shorter;
}
QString withoutMark(const QString &label) {
    static const QRegularExpression mark(QStringLiteral("_(.)"));
    return QString(label).replace(mark, QStringLiteral("\\1"));
}
// Only a name, not a way to another folder.
QString onlyName(const QString &name) { return name.section(QLatin1Char('/'), -1); }
}

FilePortal::FilePortal(QObject *parent) : QDBusVirtualObject(parent), m_callers(new QDBusServiceWatcher(this)) {
    qDBusRegisterMetaType<Rule>();
    qDBusRegisterMetaType<QList<Rule>>();
    qDBusRegisterMetaType<Filter>();
    qDBusRegisterMetaType<QList<Filter>>();
    qDBusRegisterMetaType<Option>();
    qDBusRegisterMetaType<QList<Option>>();
    qDBusRegisterMetaType<Choice>();
    qDBusRegisterMetaType<QList<Choice>>();
    // Nobody waits for the answers any more.
    m_callers->setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
    connect(m_callers, &QDBusServiceWatcher::serviceUnregistered, this, [this](const QString &caller) {
        for (qsizetype i = m_questions.size() - 1; i >= 0; i--)
            if (m_questions[i].message.service() == caller) remove(i);
        m_callers->removeWatchedService(caller);
    });
}

bool FilePortal::listen() {
    auto bus = QDBusConnection::sessionBus();
    // Requests are objects below this one.
    m_active = bus.registerVirtualObject(QStringLiteral("/org/freedesktop/portal/desktop"), this, QDBusConnection::SubPath)
        && bus.registerService(QStringLiteral("org.freedesktop.impl.portal.desktop.thor_files"));
    m_callers->setConnection(bus);
    emit activeChanged();
    return m_active;
}

QVariantMap FilePortal::request() const { return m_questions.isEmpty() ? QVariantMap() : m_questions.first().about; }

QString FilePortal::introspect(const QString &path) const {
    if (path.contains(QLatin1String("/request/")))
        return QStringLiteral("<interface name=\"%1\"><method name=\"Close\"/></interface>").arg(asked);
    QString methods;
    for (const char *name : {"OpenFile", "SaveFile", "SaveFiles"})
        methods += QStringLiteral("<method name=\"%1\"><arg type=\"o\" name=\"handle\" direction=\"in\"/>"
            "<arg type=\"s\" name=\"app_id\" direction=\"in\"/><arg type=\"s\" name=\"parent_window\" direction=\"in\"/>"
            "<arg type=\"s\" name=\"title\" direction=\"in\"/><arg type=\"a{sv}\" name=\"options\" direction=\"in\"/>"
            "<arg type=\"u\" name=\"response\" direction=\"out\"/><arg type=\"a{sv}\" name=\"results\" direction=\"out\"/></method>")
            .arg(QLatin1String(name));
    return QStringLiteral("<interface name=\"%1\">%2</interface>").arg(chooser, methods);
}

bool FilePortal::handleMessage(const QDBusMessage &message, const QDBusConnection &connection) {
    if (message.type() != QDBusMessage::MethodCallMessage) return false;
    if (message.member() == QLatin1String("Close") && (message.interface().isEmpty() || message.interface() == asked)) {
        for (qsizetype i = 0; i < m_questions.size(); i++) {
            if (m_questions[i].handle != message.path()) continue;
            connection.send(message.createReply());
            finish(m_questions[i].about[QStringLiteral("id")].toInt(), 2, {});
            return true;
        }
        return false;
    }
    if (!message.interface().isEmpty() && message.interface() != chooser) return false;
    const QString method = message.member();
    const bool open = method == QLatin1String("OpenFile"), save = method == QLatin1String("SaveFile");
    if ((!open && !save && method != QLatin1String("SaveFiles")) || message.signature() != QLatin1String("osssa{sv}")) return false;

    const QVariantList arguments = message.arguments();
    const auto options = qdbus_cast<QVariantMap>(arguments[4]);
    const bool folder = open && options.value(QStringLiteral("directory")).toBool();
    QVariantMap about{
        {QStringLiteral("id"), ++m_last},
        {QStringLiteral("kind"), folder ? QStringLiteral("folder") : open ? QStringLiteral("open") : save ? QStringLiteral("save") : QStringLiteral("files")},
        // One folder is enough for every program we know.
        {QStringLiteral("several"), open && !folder && options.value(QStringLiteral("multiple")).toBool()},
        {QStringLiteral("app"), arguments[1].toString()},
    };

    QString start = text(take<QByteArray>(options, "current_folder", "ay"));
    QString name = onlyName(options.value(QStringLiteral("current_name")).toString());
    if (const QString file = text(take<QByteArray>(options, "current_file", "ay")); save && !file.isEmpty()) {
        if (start.isEmpty()) start = file.section(QLatin1Char('/'), 0, -2);
        if (name.isEmpty()) name = onlyName(file);
    }
    about[QStringLiteral("folder")] = start;
    about[QStringLiteral("name")] = name;
    QStringList names;
    if (!open && !save) {
        const auto files = take<QList<QByteArray>>(options, "files", "aay");
        for (const QByteArray &file : files)
            if (const QString one = onlyName(text(file)); !one.isEmpty()) names += one;
    }
    about[QStringLiteral("names")] = names;

    auto filters = take<QList<Filter>>(options, "filters", "a(sa(us))");
    const auto current = take<Filter>(options, "current_filter", "(sa(us))");
    const auto same = [&current](const Filter &filter) { return filter.name == current.name; };
    // A program may also send only this one.
    if (filters.isEmpty() && !current.name.isEmpty()) filters += current;
    QVariantList shown, sent;
    for (const Filter &filter : std::as_const(filters)) {
        QStringList globs, types;
        for (const Rule &rule : filter.rules) (rule.kind == 0 ? globs : types) += rule.text;
        shown += QVariantMap{{QStringLiteral("name"), plain(filter.name)}, {QStringLiteral("globs"), globs}, {QStringLiteral("types"), types}};
        sent += QVariant::fromValue(filter);
    }
    about[QStringLiteral("filters")] = shown;
    const auto chosen = std::find_if(filters.cbegin(), filters.cend(), same);
    about[QStringLiteral("filter")] = filters.isEmpty() ? -1 : chosen == filters.cend() ? 0 : int(chosen - filters.cbegin());

    QVariantList choices;
    for (const Choice &choice : take<QList<Choice>>(options, "choices", "a(ssa(ss)s)")) {
        QVariantList items;
        for (const Option &option : choice.options)
            items += QVariantMap{{QStringLiteral("id"), option.id}, {QStringLiteral("label"), withoutMark(option.label)}};
        QString value = choice.value;
        // Without options, it is something to turn on or off.
        if (value.isEmpty()) value = choice.options.isEmpty() ? QStringLiteral("false") : choice.options.first().id;
        choices += QVariantMap{{QStringLiteral("id"), choice.id}, {QStringLiteral("label"), withoutMark(choice.label)},
            {QStringLiteral("options"), items}, {QStringLiteral("value"), value}};
    }
    about[QStringLiteral("choices")] = choices;

    message.setDelayedReply(true);
    m_questions += Question{about, sent, arguments[0].value<QDBusObjectPath>().path(), message, connection};
    if (!message.service().isEmpty()) m_callers->addWatchedService(message.service());
    if (m_questions.size() == 1) emit requestChanged();
    return true;
}

void FilePortal::answer(int id, const QStringList &paths, int filter, const QVariantMap &choices) {
    const auto question = std::find_if(m_questions.cbegin(), m_questions.cend(),
        [id](const Question &q) { return q.about[QStringLiteral("id")] == id; });
    if (question == m_questions.cend()) return;
    QStringList uris;
    for (const QString &path : paths) uris += QString::fromLatin1(QUrl::fromLocalFile(path).toEncoded());
    QVariantMap results{{QStringLiteral("uris"), uris}};
    if (question->about[QStringLiteral("kind")] == QLatin1String("open")) results[QStringLiteral("writable")] = true;
    if (filter >= 0 && filter < question->filters.size()) results[QStringLiteral("current_filter")] = question->filters[filter];
    QList<Option> chosen;
    for (const QVariant &choice : question->about[QStringLiteral("choices")].toList()) {
        const QString key = choice.toMap()[QStringLiteral("id")].toString();
        chosen += Option{key, choices.value(key, choice.toMap()[QStringLiteral("value")]).toString()};
    }
    if (!chosen.isEmpty()) results[QStringLiteral("choices")] = QVariant::fromValue(chosen);
    finish(id, 0, results);
}

void FilePortal::cancel(int id) { finish(id, 1, {}); }

void FilePortal::finish(int id, uint response, const QVariantMap &results) {
    for (qsizetype i = 0; i < m_questions.size(); i++) {
        if (m_questions[i].about[QStringLiteral("id")] != id) continue;
        m_questions[i].connection.send(m_questions[i].message.createReply({response, results}));
        remove(i);
        return;
    }
}

void FilePortal::remove(qsizetype at) {
    m_questions.removeAt(at);
    if (at == 0) emit requestChanged();
}
