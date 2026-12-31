// Shows pictures in the file manager as squares with round corners.
#include <KIO/ThumbnailCreator>
#include <KPluginFactory>
#include <QImageReader>
#include <QPainter>

class Pictures : public KIO::ThumbnailCreator {
    Q_OBJECT
public:
    using ThumbnailCreator::ThumbnailCreator;

    KIO::ThumbnailResult create(const KIO::ThumbnailRequest &request) override {
        const int side = qMin(request.targetSize().width(), request.targetSize().height());
        QImageReader reader(request.url().toLocalFile());
        reader.setAutoTransform(true);
        const QSize size = reader.size();
        // Tiny ones, such as icons, stay as they are.
        const bool tiny = size.isValid() && qMax(size.width(), size.height()) * 2 < side;
        if (size.isValid() && !tiny) reader.setScaledSize(size.scaled(side, side, Qt::KeepAspectRatioByExpanding));
        QImage picture = reader.read();
        if (picture.isNull()) return KIO::ThumbnailResult::fail();
        if (tiny) return KIO::ThumbnailResult::pass(picture);
        if (!size.isValid()) picture = picture.scaled(side, side, Qt::KeepAspectRatioByExpanding, Qt::SmoothTransformation);

        // Clear corners also keep the file manager from adding a frame.
        QImage square(side, side, QImage::Format_ARGB32_Premultiplied);
        square.fill(Qt::transparent);
        QPainter painter(&square);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.setPen(Qt::NoPen);
        painter.setBrush(picture);
        const QPoint corner((side - picture.width()) / 2, (side - picture.height()) / 2);
        painter.setBrushOrigin(corner);
        painter.drawRoundedRect(square.rect(), side / 8.0, side / 8.0);
        // The edge that folders have. Without it, a dark picture looks like a hole.
        QLinearGradient light(0, 0, side, side);
        for (const auto &[at, alpha] : {std::pair(0.0, 0.95), {0.32, 0.24}, {0.72, 0.14}, {1.0, 0.55}})
            light.setColorAt(at, QColor::fromRgbF(1, 1, 1, alpha));
        const qreal width = side * 1.1 / 80;
        painter.setPen(QPen(QBrush(light), width));
        painter.setBrush(Qt::NoBrush);
        const QRectF edge = QRectF(square.rect()).adjusted(width / 2, width / 2, -width / 2, -width / 2);
        painter.drawRoundedRect(edge, (side - width) / 8, (side - width) / 8);
        painter.end();
        return KIO::ThumbnailResult::pass(square);
    }
};

K_PLUGIN_CLASS_WITH_JSON(Pictures, "thorpictures.json")
#include "Pictures.moc"
