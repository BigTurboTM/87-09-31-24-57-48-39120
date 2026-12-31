// How KDE's programs look in our desktop: windows of dark, see-through grey, which niri
// blurs the wallpaper behind, and glass buttons, menus and fields. Plasma's own style
// "Union" draws the rest, with the settings in ../union.
#include "Places.h"
#include <QtWidgets>
#include <QStylePlugin>

namespace {

// Menus are over a window, so they are darker than glass on the wallpaper.
constexpr qreal menuOpacity = 0.75;
constexpr int iconSize = 18;

QRectF drawn(const QRect &rect) { return QRectF(rect).adjusted(1, 1, -1, -1); }

// The edge of glass catches the light at the top.
QPen edge(const QRectF &rect, int top, int bottom) {
    QLinearGradient light(rect.topLeft(), rect.bottomLeft());
    light.setColorAt(0, QColor(255, 255, 255, top));
    light.setColorAt(0.4, QColor(255, 255, 255, 18));
    light.setColorAt(1, QColor(255, 255, 255, bottom));
    return {QBrush(light), 1};
}

void capsule(QPainter *painter, const QRect &area, bool lit = false) {
    const QRectF rect = drawn(area);
    painter->save();
    painter->setRenderHint(QPainter::Antialiasing);
    painter->setBrush(lit ? Look::high : QColor(255, 255, 255, 26));
    painter->setPen(QPen(QColor(255, 255, 255, 31), 0.8));
    painter->drawRoundedRect(rect, rect.height() / 2, rect.height() / 2);
    painter->restore();
}

void rounded(QPainter *painter, const QRectF &rect, qreal radius, const QColor &fill, const QPen &pen = Qt::NoPen) {
    painter->save();
    painter->setRenderHint(QPainter::Antialiasing);
    painter->setPen(pen);
    painter->setBrush(fill);
    painter->drawRoundedRect(rect, radius, radius);
    painter->restore();
}

QFont sized(QFont font, int pixels, int weight = Look::textWeight) {
    font.setPixelSize(pixels);
    font.setWeight(QFont::Weight(weight));
    return font;
}

// The windows that are see-through. Not menus and tooltips.
bool isWindow(const QWidget *widget) {
    const auto type = widget->windowType();
    return widget->isWindow() && (type == Qt::Window || type == Qt::Dialog || type == Qt::Sheet);
}

bool inWindow(const QWidget *widget) { return widget && widget->window() && isWindow(widget->window()); }

// The buttons that are glass. Not the small ones inside a field, such as the one that empties it.
bool isGlassButton(const QWidget *widget) {
    const QWidget *parent = widget ? widget->parentWidget() : nullptr;
    return parent && inWindow(widget) && !qobject_cast<const QLineEdit *>(parent) &&
        !qobject_cast<const QAbstractSpinBox *>(parent) && !qobject_cast<const QTabBar *>(parent) &&
        !widget->inherits("QLineEditIconButton");
}

// Lets the window's own grey show.
void clear(QWidget *widget) {
    widget->setAutoFillBackground(false);
    widget->setAttribute(Qt::WA_OpaquePaintEvent, false);
    QPalette palette = widget->palette();
    for (auto role : {QPalette::Base, QPalette::Window, QPalette::AlternateBase, QPalette::Button}) {
        QColor color = palette.color(role);
        color.setAlpha(0);
        palette.setColor(role, color);
    }
    widget->setPalette(palette);
}

// Darkens a window while a question waits in front of it.
class Shade : public QWidget {
public:
    explicit Shade(QWidget *window) : QWidget(window) {
        setObjectName(QStringLiteral("thorShade"));
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setGeometry(window->rect());
        raise();
        show();
    }

protected:
    void paintEvent(QPaintEvent *) override { QPainter(this).fillRect(rect(), QColor(0, 0, 0, 102)); }
};

// Our own words are English, so programs in other languages keep theirs.
bool inEnglish() { return QLocale().language() == QLocale::English || QLocale().language() == QLocale::C; }

// The file manager's line above the files while several are being chosen.
void shorten(QWidget *bar) {
    for (auto *layout : bar->findChildren<QHBoxLayout *>())
        if (layout->count() > 1) layout->setContentsMargins(10, 0, 16, 0);
    const bool english = inEnglish();
    for (auto *label : bar->findChildren<QLabel *>()) {
        label->setFont(sized(label->font(), Look::textSize, Look::chosenWeight));
        if (english && label->text() != QLatin1String("Select")) label->setText(QStringLiteral("Select"));
    }
    for (auto *button : bar->findChildren<QAbstractButton *>()) {
        if (!qobject_cast<QPushButton *>(button)) button->hide(); // Explains what choosing is
        else if (english && button->text() != QLatin1String("Done")) button->setText(QStringLiteral("Done"));
    }
}

// Lets the window show beside a picture in the picture viewer, too. The viewer paints that
// in each picture's own color. What someone chose instead stays, and so does the black of
// a full screen.
void clearPictures(QWidget *view) {
    const QBrush grey = QApplication::palette().base();
    auto cleared = [&grey](QPalette palette) {
        if (palette.base() == grey) palette.setColor(QPalette::Base, Qt::transparent);
        return palette;
    };
    view->setPalette(cleared(view->palette()));
    for (auto *item : static_cast<QGraphicsView *>(view)->scene()->items())
        if (item->isWidget() && !item->parentItem())
            static_cast<QGraphicsWidget *>(item)->setPalette(cleared(static_cast<QGraphicsWidget *>(item)->palette()));
}

// The viewer leaves the last picture under the next one while that appears. It would show
// at the sides now, so it goes as the next one comes.
void swapPictures(QWidget *view) {
    const auto items = static_cast<QGraphicsView *>(view)->scene()->items();
    qreal next = 1;
    for (auto *item : items)
        if (item->isWidget() && !item->parentItem() && item->zValue() >= 0)
            if (auto *fade = qobject_cast<QGraphicsOpacityEffect *>(item->graphicsEffect())) next = qMin(next, fade->opacity());
    for (auto *item : items)
        if (item->isWidget() && !item->parentItem() && item->zValue() < 0) item->setOpacity(1 - next);
}

// The viewer's strip of small pictures comes with solid tiles of its own.
void clearStrip(QWidget *strip) {
    auto css = [](const QColor &color) {
        return QStringLiteral("rgba(255, 255, 255, %1)").arg(color.alpha());
    };
    const QString sheet = QStringLiteral("QListView::item { background: transparent; border: none; border-radius: %1px; }"
                                         "QListView::item:hover:!selected { background: %2; }"
                                         "QListView::item:selected { background: %3; }")
                              .arg(Look::rowRadius).arg(css(Look::low), css(Look::high));
    if (strip->styleSheet() != sheet) strip->setStyleSheet(sheet);
}

// Leaves the file manager's menu with what a finger can't do elsewhere. The program fills
// the menu again each time, right before this.
void shortenMenu(QMenu *menu) {
    QWidget *window = nullptr;
    for (auto *other : QApplication::topLevelWidgets()) {
        if (!other->inherits("DolphinMainWindow")) continue;
        for (const auto *button : other->findChildren<QToolButton *>())
            if (button->menu() == menu && button->defaultAction() &&
                button->defaultAction()->objectName() == QLatin1String("hamburger_menu"))
                window = other;
    }
    if (!window) return;
    const auto all = window->actions(); // Its shortcuts work through these
    QList<QAction *> kept;
    for (const auto &[name, words] : {std::pair("create_dir", "New folder"), std::pair("toggle_selection_mode", "Select"),
                                      std::pair("edit_undo", ""), std::pair("show_hidden_files", "Hidden files")}) {
        const auto action = std::find_if(all.begin(), all.end(), [name](auto *one) { return one->objectName() == QLatin1String(name); });
        if (action == all.end()) return; // Another version of the program. All of its menu is better than half of ours.
        if (*words && inEnglish()) (*action)->setText(QLatin1String(words));
        kept << *action;
    }
    menu->clear();
    menu->addActions(kept);
}

// Takes buttons out of rows that show too many. What they do is still in the program's menu.
void shortenRow(QToolBar *bar) {
    const QString program = QCoreApplication::applicationName();
    const auto actions = bar->actions();
    for (auto *action : actions) {
        const QString name = action->objectName();
        auto *button = qobject_cast<QToolButton *>(bar->widgetForAction(action));
        if (program == QLatin1String("kwrite")) {
            // The same picture as the button beside it.
            if (name == QLatin1String("file_save_as")) bar->removeAction(action);
        } else if (name == QLatin1String("extract")) {
            if (!button) continue;
            button->setToolButtonStyle(Qt::ToolButtonTextOnly);
            button->setPopupMode(QToolButton::DelayedPopup); // Its right end would open a menu
        } else if ((button || action->isSeparator()) && name != QLatin1String("hamburger_menu")) {
            bar->removeAction(action);
        }
    }
}

// Archives show names and sizes, not how they were packed.
void shortenArchive(QTreeView *view) {
    auto *header = view->header();
    header->setStretchLastSection(false);
    for (int i = 0; i < header->count(); ++i) {
        const QString title = view->model()->headerData(i, Qt::Horizontal).toString();
        header->setSectionHidden(i, i > 1 || (i == 1 && inEnglish() && !title.endsWith(QLatin1String("Size"))));
        header->setSectionResizeMode(i, i ? QHeaderView::ResizeToContents : QHeaderView::Stretch);
    }
}

// Choosing where to extract an archive: only that. With its column of options, the window
// would be wider than the Thor's screen.
void shortenExtraction(QWidget *dialog) {
    for (auto *child : dialog->findChildren<QWidget *>(Qt::FindDirectChildrenOnly))
        if (child->findChild<QWidget *>(QStringLiteral("extractAllLabel")) || child->metaObject() == &QFrame::staticMetaObject)
            child->hide();
    // Its file name and file type mean nothing for a folder.
    for (auto *box : dialog->findChildren<QComboBox *>())
        if (box->inherits("KUrlComboBox") || box->inherits("KFileFilterCombo")) box->hide();
    for (auto *label : dialog->findChildren<QLabel *>())
        if (label->buddy() && qobject_cast<QComboBox *>(label->buddy())) label->hide();
    dialog->resize(620, dialog->screen()->availableGeometry().height());
}

// Starts the title of the file manager where the folders below it start. How far that is from
// the edge depends on the window's width, so this runs whenever the files are painted.
void lineUp(QWidget *files) {
    auto *title = files->window()->findChild<QWidget *>(QStringLiteral("thorTitle"));
    if (!title || !title->isVisible()) return;
    const auto *view = static_cast<QGraphicsView *>(files);
    qreal start = -1;
    for (auto *item : view->scene()->items()) {
        const auto *file = item->isVisible() ? item->toGraphicsObject() : nullptr;
        if (!file || !file->inherits("KItemListWidget")) continue;
        const QRectF area = view->viewportTransform().mapRect(file->sceneBoundingRect());
        // Below each other, icons are at the left. Beside each other, in the middle, 72 wide.
        const qreal left = area.width() > 2 * area.height() ? area.left() + 4 : area.center().x() - 36;
        if (start < 0 || left < start) start = left;
    }
    if (start < 0) return; // No files. The title stays where it is.
    const int margin = view->viewport()->mapTo(files->window(), QPointF(start, 0)).x() - title->mapTo(files->window(), QPoint()).x() - 4;
    if (margin >= 0 && margin < 80 && margin != title->contentsMargins().left()) title->setContentsMargins(margin, 0, 0, 0);
}

// Settings are often larger than the Thor's top screen, which would leave their buttons
// beyond its edge. Then the page scrolls instead.
void fit(QWidget *window) {
    const QSize most = window->screen()->availableGeometry().size() - 2 * QSize(Look::gap, Look::gap);
    if (window->height() <= most.height() && window->width() <= most.width()) return;
    int width = window->width();
    for (auto *pages : window->findChildren<QStackedWidget *>()) {
        QWidget *view = pages->parentWidget();
        if (!view->inherits("KPageView") || !view->layout() || window->minimumSizeHint().height() <= most.height()) continue;
        width += qMax(0, pages->minimumSizeHint().width() - pages->width()) + Look::gap;
        auto *area = new QScrollArea;
        area->setFrameShape(QFrame::NoFrame);
        area->setWidgetResizable(true);
        delete view->layout()->replaceWidget(pages, area);
        area->setWidget(pages);
        pages->show();
        QScroller::grabGesture(area->viewport(), QScroller::TouchGesture);
        break;
    }
    if (window->layout()) window->layout()->activate();
    window->resize(qMin(width, most.width()), qMin(window->height(), most.height()));
}

} // namespace

class GlassStyle : public QProxyStyle {
    Q_OBJECT

public:
    GlassStyle() : QProxyStyle(QStringLiteral("Union")) {}

    using QProxyStyle::polish;
    void polish(QWidget *widget) override {
        QProxyStyle::polish(widget);
        if (auto *view = qobject_cast<QAbstractItemView *>(widget)) view->setAlternatingRowColors(false);
        if (auto *menu = qobject_cast<QMenu *>(widget)) {
            disconnect(menu, &QMenu::aboutToShow, this, nullptr);
            connect(menu, &QMenu::aboutToShow, this, [menu] { shortenMenu(menu); });
        }
        if (qobject_cast<QMenu *>(widget) || widget->inherits("QComboBoxPrivateContainer")) {
            widget->setAttribute(Qt::WA_TranslucentBackground);
            return;
        }
        polishFiles(widget);
        if (isWindow(widget)) {
            makeSeeThrough(widget);
            return;
        }
        if (!inWindow(widget)) return;
        // The text editor paints over what was there before.
        if (widget->inherits("KateViewInternal") || widget->inherits("KateIconBorder"))
            widget->setAttribute(Qt::WA_OpaquePaintEvent, false);
        if (widget->inherits("KateScrollBar")) clear(widget);
        if (auto *area = qobject_cast<QAbstractScrollArea *>(widget); area && area->viewport()) clear(area->viewport());
        if (qobject_cast<QHeaderView *>(widget) || qobject_cast<QAbstractScrollArea *>(widget->parentWidget()) ||
            (widget->autoFillBackground() && !qobject_cast<QTextEdit *>(widget)))
            clear(widget);
    }

    void unpolish(QWidget *widget) override {
        widget->removeEventFilter(this);
        QProxyStyle::unpolish(widget);
    }

    void drawPrimitive(PrimitiveElement element, const QStyleOption *option, QPainter *painter,
                       const QWidget *widget) const override {
        switch (element) {
        case PE_FrameFocusRect:
            if (!(option->state & State_KeyboardFocusChange)) return;
            break;
        case PE_PanelItemViewRow:
        case PE_FrameMenu:
        case PE_FrameTabWidget:
        case PE_FrameTabBarBase:
            return;
        case PE_PanelItemViewItem:
            drawItem(option, painter, widget);
            return;
        case PE_PanelToolBar:
        case PE_Widget:
        case PE_IndicatorDockWidgetResizeHandle:
        case PE_IndicatorToolBarSeparator:
            if (inWindow(widget)) return;
            break;
        case PE_PanelLineEdit:
        case PE_FrameLineEdit:
            // The path in the file manager is its title.
            if (widget && widget->inherits("KUrlNavigator")) return;
            break;
        case PE_PanelMenu: {
            painter->save();
            painter->setCompositionMode(QPainter::CompositionMode_Source);
            painter->fillRect(option->rect, Qt::transparent);
            painter->restore();
            const QRectF rect = QRectF(option->rect).adjusted(0.5, 0.5, -0.5, -0.5);
            QColor fill = Look::view;
            fill.setAlphaF(menuOpacity);
            rounded(painter, rect, Look::menuRadius, fill, edge(rect, 80, 46));
            return;
        }
        default:
            break;
        }
        QProxyStyle::drawPrimitive(element, option, painter, widget);
    }

    void drawControl(ControlElement element, const QStyleOption *option, QPainter *painter,
                     const QWidget *widget) const override {
        switch (element) {
        case CE_ToolBar:
        case CE_Splitter:
        case CE_MenuBarEmptyArea:
        case CE_MenuEmptyArea:
        case CE_HeaderSection:
        case CE_HeaderEmptyArea:
            return;
        case CE_TabBarTab:
            if (auto *tab = qstyleoption_cast<const QStyleOptionTab *>(option)) {
                drawTab(tab, painter, widget);
                return;
            }
            break;
        case CE_MenuBarItem:
            if (auto *item = qstyleoption_cast<const QStyleOptionMenuItem *>(option)) {
                if (item->state & State_Selected) capsule(painter, item->rect, true);
                painter->setPen(Look::text);
                painter->drawText(item->rect, Qt::AlignCenter | mnemonics(option, widget), item->text);
                return;
            }
            break;
        case CE_HeaderLabel:
        case CE_Header:
            if (auto *header = qstyleoption_cast<const QStyleOptionHeader *>(option)) {
                painter->save();
                painter->setPen(Look::second);
                // Archives have one size left, see above.
                const bool size = widget && widget->parentWidget() && widget->parentWidget()->inherits("ArchiveView") &&
                    header->text.endsWith(QLatin1String("Size"));
                painter->drawText(header->rect.adjusted(10, 0, -10, 0), int(header->textAlignment) | Qt::AlignVCenter,
                                  size ? QStringLiteral("Size") : header->text);
                painter->restore();
                return;
            }
            break;
        case CE_MenuItem:
            if (auto *item = qstyleoption_cast<const QStyleOptionMenuItem *>(option)) {
                drawMenuItem(item, painter, widget);
                return;
            }
            break;
        case CE_PushButton:
            if (auto *button = qstyleoption_cast<const QStyleOptionButton *>(option)) {
                drawButton(button, painter, widget);
                return;
            }
            break;
        default:
            break;
        }
        QProxyStyle::drawControl(element, option, painter, widget);
    }

    void drawComplexControl(ComplexControl control, const QStyleOptionComplex *option, QPainter *painter,
                            const QWidget *widget) const override {
        if (auto *button = qstyleoption_cast<const QStyleOptionToolButton *>(option); button && control == CC_ToolButton) {
            // No small arrow on buttons that open a menu.
            QStyleOptionToolButton plain(*button);
            if (!(plain.features & QStyleOptionToolButton::MenuButtonPopup))
                plain.features &= ~QStyleOptionToolButton::ToolButtonFeatures(QStyleOptionToolButton::HasMenu);
            if (isGlassButton(widget)) drawToolButton(plain, painter);
            else QProxyStyle::drawComplexControl(control, &plain, painter, widget);
            return;
        }
        if (auto *bar = qstyleoption_cast<const QStyleOptionSlider *>(option); bar && control == CC_ScrollBar) {
            if (bar->maximum <= bar->minimum) return;
            const QRectF handle = subControlRect(control, option, SC_ScrollBarSlider, widget);
            const QRectF line = bar->orientation == Qt::Vertical
                ? QRectF(option->rect.right() - 5, handle.top() + 4, 3, handle.height() - 8)
                : QRectF(handle.left() + 4, option->rect.bottom() - 5, handle.width() - 8, 3);
            rounded(painter, line, 1.5, QColor(255, 255, 255, 90));
            return;
        }
        QProxyStyle::drawComplexControl(control, option, painter, widget);
    }

    int pixelMetric(PixelMetric metric, const QStyleOption *option, const QWidget *widget) const override {
        switch (metric) {
        case PM_DefaultFrameWidth:
            // The text editor keeps this much room around the text.
            if (widget && widget->inherits("KTextEditor::ViewPrivate")) return 12;
            return QProxyStyle::pixelMetric(metric, option, widget);
        case PM_MenuVMargin:
        case PM_ToolBarItemMargin:
        case PM_ToolBarFrameWidth:
            return 6;
        case PM_MenuHMargin:
        case PM_MenuPanelWidth:
            return 0;
        case PM_ToolBarItemSpacing:
        case PM_DockWidgetSeparatorExtent:
        case PM_ScrollBarExtent:
            return Look::gap;
        default:
            return QProxyStyle::pixelMetric(metric, option, widget);
        }
    }

    int styleHint(StyleHint hint, const QStyleOption *option, const QWidget *widget,
                  QStyleHintReturn *data) const override {
        if (hint == SH_DialogButtonBox_ButtonsHaveIcons) return 0;
        if (hint == SH_DialogButtonLayout) return QDialogButtonBox::GnomeLayout;
        return QProxyStyle::styleHint(hint, option, widget, data);
    }

    QSize sizeFromContents(ContentsType type, const QStyleOption *option, const QSize &size,
                           const QWidget *widget) const override {
        if (auto *item = qstyleoption_cast<const QStyleOptionMenuItem *>(option); item && type == CT_MenuItem) {
            if (item->menuItemType == QStyleOptionMenuItem::Separator) return {10, 9};
            const QFontMetrics metrics(sized(item->font, Look::textSize));
            return {metrics.horizontalAdvance(name(item)) + 82, Look::rowHeight - 4};
        }
        if (auto *tab = qstyleoption_cast<const QStyleOptionTab *>(option); tab && type == CT_TabBarTab) {
            const QFontMetrics metrics(sized(widget ? widget->font() : QFont(), Look::textSize, Look::chosenWeight));
            return {metrics.size(Qt::TextShowMnemonic, tab->text).width() + 30 + tab->leftButtonSize.width() +
                        tab->rightButtonSize.width(), Look::rowHeight};
        }
        if (auto *button = qstyleoption_cast<const QStyleOptionButton *>(option); button && type == CT_PushButton) {
            if (button->text.isEmpty()) return {Look::buttonHeight, Look::buttonHeight};
            const QFontMetrics metrics(sized(widget ? widget->font() : QFont(), Look::textSize, Look::chosenWeight));
            const int width = metrics.size(Qt::TextShowMnemonic, button->text).width() + 36;
            return {inDialogButtons(widget) ? qMax(width, 104) : width, Look::buttonHeight};
        }
        if (auto *button = qstyleoption_cast<const QStyleOptionToolButton *>(option);
            button && type == CT_ToolButton && isGlassButton(widget)) {
            if (!showsText(*button)) return {Look::buttonHeight, Look::buttonHeight};
            const QFontMetrics metrics(sized(button->font, Look::textSize));
            return {metrics.size(Qt::TextShowMnemonic, button->text).width() + (button->icon.isNull() ? 28 : 54),
                    Look::buttonHeight};
        }
        return QProxyStyle::sizeFromContents(type, option, size, widget);
    }

    bool eventFilter(QObject *object, QEvent *event) override {
        auto *widget = qobject_cast<QWidget *>(object);
        if (!widget) return false;
        if (widget->inherits("Gwenview::ThumbnailBarView")) {
            if (event->type() == QEvent::StyleChange) QTimer::singleShot(0, widget, [widget] { clearStrip(widget); });
            return false;
        }
        if (auto *bar = qobject_cast<QToolBar *>(widget)) {
            if (event->type() == QEvent::ActionAdded) QTimer::singleShot(0, bar, [bar] { shortenRow(bar); });
            return false;
        }
        if (auto *view = qobject_cast<QGraphicsView *>(widget)) {
            if (event->type() == QEvent::PaletteChange) QTimer::singleShot(0, view, [view] { clearPictures(view); });
            return false;
        }
        if (auto *view = qobject_cast<QGraphicsView *>(widget->parentWidget())) {
            if (event->type() != QEvent::Paint) return false;
            if (view->inherits("KItemListContainerViewport")) QTimer::singleShot(0, view, [view] { lineUp(view); });
            else swapPictures(view);
            return false;
        }
        if (!widget->isWindow()) {
            // The room beside the title changes after the files are painted.
            if (widget->objectName() == QLatin1String("thorTitle") &&
                (event->type() == QEvent::Move || event->type() == QEvent::Resize || event->type() == QEvent::Show))
                QTimer::singleShot(0, widget, [widget] {
                    for (auto *view : widget->window()->findChildren<QGraphicsView *>())
                        if (view->inherits("KItemListContainerViewport") && view->isVisible()) lineUp(view);
                });
            // A window that became a page of another one needs nothing.
            if (!widget->inherits("SelectionMode::TopBar")) return false;
            if (event->type() == QEvent::Resize || event->type() == QEvent::Show || event->type() == QEvent::LayoutRequest)
                QTimer::singleShot(0, widget, [widget] { shorten(widget); });
            return false;
        }
        switch (event->type()) {
        case QEvent::Paint: {
            QColor grey = Look::acrylic;
            grey.setAlphaF(Look::acrylicOpacity);
            QPainter painter(widget);
            painter.setCompositionMode(QPainter::CompositionMode_Source);
            painter.fillRect(static_cast<QPaintEvent *>(event)->rect(), grey);
            break;
        }
        case QEvent::Show:
            if (event->spontaneous() || widget->windowType() != Qt::Dialog) break;
            if (widget->inherits("Kerfuffle::ExtractionDialog")) shortenExtraction(widget);
            fit(widget);
            break;
        case QEvent::WindowBlocked:
            if (!shade(widget)) new Shade(widget);
            break;
        case QEvent::WindowUnblocked:
            delete shade(widget);
            break;
        case QEvent::Resize:
            if (auto *cover = shade(widget)) cover->setGeometry(widget->rect());
            break;
        default:
            break;
        }
        return false;
    }

private:
    static QWidget *shade(QWidget *window) {
        return window->findChild<QWidget *>(QStringLiteral("thorShade"), Qt::FindDirectChildrenOnly);
    }

    void makeSeeThrough(QWidget *window) {
        window->setAttribute(Qt::WA_TranslucentBackground);
        // Some of KDE's windows exist before they have a style. Without this, they would
        // stay opaque. Qt would only create them again to show them, and it never does that
        // with a dialog of files, which our own window takes the place of.
        if (auto *handle = window->windowHandle();
            handle && handle->handle() && !handle->isVisible() && !handle->format().hasAlpha()) {
            auto format = handle->requestedFormat();
            format.setAlphaBufferSize(8);
            handle->setFormat(format);
            handle->destroy();
            handle->create();
        }
        window->installEventFilter(this);
    }

    // What only the file manager, the file dialogs and the programs that open files have.
    void polishFiles(QWidget *widget) {
        if (widget->inherits("KFilePlacesView")) {
            widget->setMinimumWidth(156);
            Places::draw(static_cast<QListView *>(widget));
        } else if (widget->inherits("Gwenview::ThumbnailBarView")) {
            // Not twice, as its own colors come and go.
            widget->removeEventFilter(this);
            widget->installEventFilter(this);
            QTimer::singleShot(0, widget, [widget] { clearStrip(widget); });
        } else if (widget->inherits("Gwenview::DocumentViewContainer")) {
            widget->installEventFilter(this);
            static_cast<QGraphicsView *>(widget)->viewport()->installEventFilter(this);
            QTimer::singleShot(0, widget, [widget] { clearPictures(widget); });
        } else if (widget->inherits("Gwenview::ZoomWidget")) {
            // The list beside them has "Fit" too, and two fingers do what the slider does.
            // With both, the window would be wider than its place.
            for (auto *child : widget->findChildren<QWidget *>(Qt::FindDirectChildrenOnly))
                if (child->inherits("Gwenview::ZoomSlider") || qobject_cast<QToolButton *>(child)) child->hide();
        } else if (auto *view = qobject_cast<QTreeView *>(widget); view && QCoreApplication::applicationName() == QLatin1String("ark")) {
            // It comes here before it is known what it is, and has columns once an archive is read.
            QTimer::singleShot(0, view, [view] {
                if (!view->inherits("ArchiveView")) return;
                const auto later = [view] { QTimer::singleShot(0, view, [view] { shortenArchive(view); }); };
                connect(view->model(), &QAbstractItemModel::columnsInserted, view, later);
                connect(view->model(), &QAbstractItemModel::modelReset, view, later);
                connect(view->model(), &QAbstractItemModel::layoutChanged, view, later);
                shortenArchive(view);
            });
        } else if (auto *bar = qobject_cast<QToolBar *>(widget); bar && bar->objectName() == QLatin1String("mainToolBar") &&
                   (QCoreApplication::applicationName() == QLatin1String("ark") ||
                    QCoreApplication::applicationName() == QLatin1String("kwrite"))) {
            widget->removeEventFilter(this);
            widget->installEventFilter(this);
            QTimer::singleShot(0, bar, [bar] { shortenRow(bar); });
        } else if (widget->inherits("KItemListContainerViewport")) {
            static_cast<QGraphicsView *>(widget)->viewport()->installEventFilter(this);
        } else if (widget->inherits("DolphinUrlNavigator")) {
            widget->setObjectName(QStringLiteral("thorTitle"));
            widget->installEventFilter(this);
        } else if (widget->inherits("SelectionMode::TopBar")) {
            widget->installEventFilter(this);
        } else if (auto *bar = qobject_cast<QToolBar *>(widget); bar && bar->objectName() == QLatin1String("KFileWidget::toolbar")) {
            // Without its slider for the size of icons, the dialog fits the top screen.
            const auto actions = bar->actions();
            for (qsizetype i = 1; i + 1 < actions.size(); ++i)
                if (qobject_cast<QSlider *>(bar->widgetForAction(actions[i])))
                    for (auto *action : {actions[i - 1], actions[i], actions[i + 1]}) bar->removeAction(action);
            for (auto *parent = bar->parentWidget(); parent; parent = parent->parentWidget())
                if (parent->inherits("KFileWidget")) parent->setMinimumWidth(0);
        } else if (widget->inherits("KDEPrivate::KUrlNavigatorDropDownButton")) {
            widget->setFixedWidth(0);
        } else if (widget->inherits("KDEPrivate::KUrlNavigatorButton")) {
            widget->setFont(sized(widget->font(), Look::titleSize, Look::titleWeight));
        }
    }

    static bool inDialogButtons(const QWidget *widget) {
        return widget && qobject_cast<QDialogButtonBox *>(widget->parentWidget());
    }

    // The one white button: what the question is about, or else what Enter presses.
    static bool isMain(const QWidget *widget, bool enter) {
        const auto *button = qobject_cast<const QAbstractButton *>(widget);
        const auto *box = button ? qobject_cast<const QDialogButtonBox *>(button->parentWidget()) : nullptr;
        if (!box) return enter;
        for (auto role : {QDialogButtonBox::AcceptRole, QDialogButtonBox::YesRole, QDialogButtonBox::DestructiveRole})
            for (const auto *other : box->buttons())
                if (box->buttonRole(const_cast<QAbstractButton *>(other)) == role) return other == button;
        return enter;
    }

    static bool showsText(const QStyleOptionToolButton &button) {
        return !button.text.isEmpty() && (button.icon.isNull() || button.toolButtonStyle == Qt::ToolButtonTextOnly ||
                                          button.toolButtonStyle == Qt::ToolButtonTextBesideIcon);
    }

    // Without its shortcut.
    static QString name(const QStyleOptionMenuItem *item) { return item->text.section(QLatin1Char('\t'), 0, 0); }

    int mnemonics(const QStyleOption *option, const QWidget *widget) const {
        return proxy()->styleHint(SH_UnderlineShortcut, option, widget) ? Qt::TextShowMnemonic : Qt::TextHideMnemonic;
    }

    static void drawItem(const QStyleOption *option, QPainter *painter, const QWidget *widget) {
        const bool chosen = option->state & State_Selected;
        if (!chosen && !(option->state & State_MouseOver)) return;
        const QColor fill = chosen ? Look::chosen : Look::low;
        const auto *item = qstyleoption_cast<const QStyleOptionViewItem *>(option);
        // A row of several columns comes in pieces, which have to join.
        const bool piece = item && qobject_cast<const QAbstractItemView *>(widget) &&
            item->viewItemPosition != QStyleOptionViewItem::OnlyOne &&
            item->viewItemPosition != QStyleOptionViewItem::Invalid;
        if (piece) painter->fillRect(option->rect, fill);
        else rounded(painter, QRectF(option->rect).adjusted(0.5, 0.5, -0.5, -0.5), 12, fill,
                     chosen ? QPen(QColor(255, 255, 255, 46)) : QPen(Qt::NoPen));
    }

    void drawMenuItem(const QStyleOptionMenuItem *item, QPainter *painter, const QWidget *widget) const {
        if (item->menuItemType == QStyleOptionMenuItem::Separator) return;
        const QRect row = item->rect.adjusted(6, 1, -6, -1);
        const QRect icon(row.left() + 10, row.center().y() - iconSize / 2 + 1, iconSize, iconSize);
        const bool enabled = item->state & State_Enabled;
        if (enabled && item->state & State_Selected) rounded(painter, row, Look::rowRadius - 1, Look::high);
        painter->save();
        painter->setOpacity(enabled ? 1 : 0.4);
        if (item->checked) QIcon::fromTheme(QStringLiteral("dialog-ok")).paint(painter, icon);
        else item->icon.paint(painter, icon);
        painter->setFont(sized(item->font, Look::textSize));
        painter->setPen(Look::text);
        painter->drawText(row.adjusted(38, 0, -10, 0), Qt::AlignVCenter | mnemonics(item, widget), name(item));
        if (item->menuItemType == QStyleOptionMenuItem::SubMenu)
            QIcon::fromTheme(QStringLiteral("go-next")).paint(painter, QRect(row.right() - 22, row.center().y() - 6, 14, 14));
        painter->restore();
    }

    static void drawTab(const QStyleOptionTab *tab, QPainter *painter, const QWidget *widget) {
        const bool chosen = tab->state & State_Selected;
        const QRect area = tab->rect.adjusted(2, 2, -2, -2);
        if (chosen || tab->state & State_MouseOver) rounded(painter, area, Look::rowRadius, chosen ? Look::chosen : Look::low);
        QRect label = area.adjusted(12, 0, -12, 0);
        if (!tab->leftButtonSize.isEmpty()) label.setLeft(label.left() + tab->leftButtonSize.width());
        if (!tab->rightButtonSize.isEmpty()) label.setRight(label.right() - tab->rightButtonSize.width());
        const QFont font = sized(widget ? widget->font() : painter->font(), Look::textSize, chosen ? Look::chosenWeight : Look::textWeight);
        painter->save();
        painter->setOpacity(tab->state & State_Enabled ? 1 : 0.4);
        painter->setFont(font);
        painter->setPen(chosen ? Look::text : Look::second);
        painter->drawText(label, Qt::AlignCenter | Qt::TextHideMnemonic,
                          QFontMetrics(font).elidedText(tab->text, Qt::ElideMiddle, label.width() + 2, Qt::TextShowMnemonic));
        painter->restore();
    }

    void drawButton(const QStyleOptionButton *button, QPainter *painter, const QWidget *widget) const {
        const bool enter = button->features & QStyleOptionButton::DefaultButton;
        const bool main = !button->text.isEmpty() && isMain(widget, enter);
        const bool lit = button->state & (State_Sunken | State_On | State_MouseOver);
        const bool flat = button->features & QStyleOptionButton::Flat && !lit;
        const QRectF rect = drawn(button->rect);
        painter->save();
        painter->setOpacity(button->state & State_Enabled ? 1 : 0.4);
        if (main) {
            QColor fill = Look::mainFill;
            if (lit) fill.setAlphaF(0.85);
            rounded(painter, rect, rect.height() / 2, fill);
        } else if (!flat || qobject_cast<const QPushButton *>(widget)) {
            capsule(painter, button->rect, lit);
        }
        if (button->text.isEmpty()) {
            button->icon.paint(painter, alignedRect(button->direction, Qt::AlignCenter, {iconSize, iconSize}, button->rect));
        } else {
            painter->setFont(sized(widget ? widget->font() : painter->font(), Look::textSize, main ? Look::chosenWeight : 500));
            painter->setPen(main ? Look::mainText : Look::text);
            painter->drawText(button->rect, Qt::AlignCenter | mnemonics(button, widget), button->text);
        }
        painter->restore();
        // What Enter, or A on the gamepad, presses.
        if (!main && (enter || (button->state & State_HasFocus && button->state & State_KeyboardFocusChange)))
            rounded(painter, rect, rect.height() / 2, Qt::transparent, QPen(Look::text, 2));
    }

    static void drawToolButton(const QStyleOptionToolButton &button, QPainter *painter) {
        capsule(painter, button.rect, button.state & (State_Sunken | State_On | State_MouseOver));
        painter->save();
        painter->setOpacity(button.state & State_Enabled ? 1 : 0.4);
        const QSize icon(iconSize, iconSize);
        if (!showsText(button)) {
            button.icon.paint(painter, alignedRect(button.direction, Qt::AlignCenter, icon, button.rect));
        } else {
            QRect rest = button.rect.adjusted(14, 0, -14, 0);
            if (!button.icon.isNull()) {
                button.icon.paint(painter, alignedRect(button.direction, Qt::AlignLeft | Qt::AlignVCenter, icon, rest));
                rest.adjust(26, 0, 0, 0);
            }
            painter->setFont(sized(button.font, Look::textSize));
            painter->setPen(Look::text);
            painter->drawText(rest, Qt::AlignCenter | Qt::TextHideMnemonic, button.text);
        }
        painter->restore();
    }
};

class GlassStylePlugin : public QStylePlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QStyleFactoryInterface_iid FILE "thorglass.json")

public:
    QStyle *create(const QString &) override {
        // Which of its looks Union takes.
        qputenv("UNION_STYLE_NAME", "glass");
        return new GlassStyle;
    }
};

#include "GlassStyle.moc"
