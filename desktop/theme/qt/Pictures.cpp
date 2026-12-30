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
        painter.end();
        return KIO::ThumbnailResult::pass(square);
    }
};

K_PLUGIN_CLASS_WITH_JSON(Pictures, "thorpictures.json")
#include "Pictures.moc"
