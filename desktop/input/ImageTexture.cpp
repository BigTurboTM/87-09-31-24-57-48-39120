#include "ImageTexture.h"

#include <QQuickWindow>
#include <QRunnable>
#include <QSGTexture>
#include <QSGTextureProvider>
#include <memory>

class ImageTexture::Provider : public QSGTextureProvider {
public:
    QSGTexture *texture() const override { return m_texture.get(); }

    void show(QQuickWindow *window, const QImage &image) {
        m_texture.reset(image.isNull() ? nullptr : window->createTextureFromImage(image));
        if (m_texture) {
            m_texture->setFiltering(QSGTexture::Linear);
            m_texture->setHorizontalWrapMode(QSGTexture::ClampToEdge);
            m_texture->setVerticalWrapMode(QSGTexture::ClampToEdge);
        }
        emit textureChanged();
    }

private:
    std::unique_ptr<QSGTexture> m_texture;
};

ImageTexture::ImageTexture(QQuickItem *parent) : QQuickItem(parent) {
    setFlag(ItemHasContents);
}

ImageTexture::~ImageTexture() = default;

void ImageTexture::setImage(const QImage &image) {
    m_image = image;
    m_changed = true;
    update();
    emit imageChanged();
}

QSGTextureProvider *ImageTexture::textureProvider() const {
    if (!m_provider)
        m_provider = new Provider;
    return m_provider;
}

QSGNode *ImageTexture::updatePaintNode(QSGNode *, UpdatePaintNodeData *) {
    textureProvider();
    if (m_changed || !m_provider->texture())
        m_provider->show(window(), m_image);
    m_changed = false;
    return nullptr;
}

void ImageTexture::invalidateSceneGraph() {
    delete m_provider;
    m_provider = nullptr;
}

void ImageTexture::releaseResources() {
    if (!m_provider)
        return;
    window()->scheduleRenderJob(
        QRunnable::create([provider = m_provider]() { delete provider; }), QQuickWindow::BeforeSynchronizingStage);
    m_provider = nullptr;
}
