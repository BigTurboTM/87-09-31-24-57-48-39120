#pragma once
#include "look.h"
#include <KFilePlacesModel>
#include <QIcon>
#include <QListView>
#include <QPainter>
#include <QStyledItemDelegate>

// The file manager's side column, drawn like the one in Settings, without headings.
//
// The view still needs its own delegate: it asks that one about each click, and crashes
// without it. So this one only draws the column. The view also takes clicks at the top of a
// group's first row for clicks on a heading, so those rows keep room for one. It is as low
// as it can be, and the first one is beyond the view's edge.
class Places : public QStyledItemDelegate {
public:
    static void draw(QListView *view) {
        QFont font = view->font();
        font.setPixelSize(1);
        view->setFont(font);
        delete view->itemDelegateForColumn(0); // Every change of style comes here
        view->setItemDelegateForColumn(0, new Places(view));
        // Only the view itself may call this by its name.
        struct Open : QAbstractScrollArea { using QAbstractScrollArea::setViewportMargins; };
        void (QAbstractScrollArea::*move)(int, int, int, int) = &Open::setViewportMargins;
        (view->*move)(0, -heading(view), 0, 0);
    }

    QSize sizeHint(const QStyleOptionViewItem &, const QModelIndex &index) const override {
        return {120, Look::rowHeight + 2 + room(index)};
    }

    void paint(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const override {
        const bool here = option.state & QStyle::State_Selected;
        const QRectF row = QRectF(option.rect).adjusted(12, 1 + room(index), -4, -1);
        painter->save();
        painter->setRenderHint(QPainter::Antialiasing);
        if (here || option.state & QStyle::State_MouseOver) {
            painter->setPen(Qt::NoPen);
            painter->setBrush(here ? Look::middle : Look::low);
            painter->drawRoundedRect(row, Look::rowRadius, Look::rowRadius);
        }
        const QRect icon(int(row.left()) + 12, int(row.center().y()) - 9, 18, 18);
        index.data(Qt::DecorationRole).value<QIcon>().paint(painter, icon);
        QFont font = option.font;
        font.setPixelSize(Look::textSize);
        font.setWeight(QFont::Weight(here ? Look::chosenWeight : Look::textWeight));
        painter->setFont(font);
        painter->setPen(here ? Look::text : Look::second);
        const QRectF label = row.adjusted(40, 0, -4, 0);
        painter->drawText(label, Qt::AlignVCenter,
                          QFontMetrics(font).elidedText(index.data().toString(), Qt::ElideRight, int(label.width())));
        painter->restore();
    }

private:
    explicit Places(QListView *view) : QStyledItemDelegate(view), m_view(view) {}

    // As high as the view takes a heading to be.
    static int heading(const QListView *view) { return view->fontMetrics().height() + 3 * (4 + view->spacing()); }

    int room(const QModelIndex &index) const {
        int before = index.row() - 1;
        while (before >= 0 && m_view->isRowHidden(before)) --before;
        const auto group = [](const QModelIndex &place) { return place.data(KFilePlacesModel::GroupRole).toString(); };
        return before >= 0 && group(index.siblingAtRow(before)) == group(index) ? 0 : heading(m_view);
    }

    QListView *m_view;
};
