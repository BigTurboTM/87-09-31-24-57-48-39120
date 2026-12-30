#pragma once
#include "look.h"
#include <QIcon>
#include <QPainter>
#include <QStyledItemDelegate>

// The file manager's side column, drawn like the one in Settings, without headings.
class Places : public QStyledItemDelegate {
public:
    using QStyledItemDelegate::QStyledItemDelegate;

    QSize sizeHint(const QStyleOptionViewItem &, const QModelIndex &) const override { return {120, Look::rowHeight + 2}; }

    void paint(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const override {
        const bool here = option.state & QStyle::State_Selected;
        const QRectF row = QRectF(option.rect).adjusted(12, 1, -4, -1);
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
};
