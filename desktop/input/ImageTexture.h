#pragma once

#include <QImage>
#include <QQuickItem>
#include <QtQml/qqmlregistration.h>

// Hands an image that changes often to a ShaderEffect. It has to be in the same
// window, but draws nothing itself.
class ImageTexture : public QQuickItem {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(QImage image READ image WRITE setImage NOTIFY imageChanged)

public:
    explicit ImageTexture(QQuickItem *parent = nullptr);
    ~ImageTexture() override;

    QImage image() const { return m_image; }
    void setImage(const QImage &image);

    bool isTextureProvider() const override { return true; }
    QSGTextureProvider *textureProvider() const override;

public slots:
    // Qt calls it when the graphics are lost.
    void invalidateSceneGraph();

signals:
    void imageChanged();

protected:
    QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;
    void releaseResources() override;

private:
    class Provider;
    QImage m_image;
    bool m_changed = false;
    // Lives on the thread that draws.
    mutable Provider *m_provider = nullptr;
};
