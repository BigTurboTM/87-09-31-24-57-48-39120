#include "glassshape.h"

#include <cmath>

// What the values stand for: units, a share of the glow, and the strongest key. Same in glass.frag.
static constexpr float k_Longest = 14, k_Strongest = 2.2f, k_StrongestKey = 1.2f;

static float smooth(float x)
{
    x = qBound(0.0f, x, 1.0f);
    return x * x * (3 - 2 * x);
}

static uchar toByte(float share)
{
    return (uchar)qBound(0, qRound(share * 255), 255);
}

QImage GlassShape::render(QSize size, const QList<Key>& keys, float unit, bool glass)
{
    QImage image(size, QImage::Format_RGBA8888_Premultiplied);
    if (image.isNull()) {
        return image;
    }
    // The bend must not change where a key's edge is blended with the ground
    image.fill(Qt::transparent);

    for (int i = 0; i < keys.size(); i++) {
        const QRectF& bounds = keys.at(i).bounds;
        const float radius = keys.at(i).radius;
        const float halfWidth = bounds.width() / 2, halfHeight = bounds.height() / 2;
        // No two neighbors lie quite the same
        const float tilt = (std::fmod(i * .618f, 1.0f) - .5f) * 3;
        const QRect area = bounds.toAlignedRect().adjusted(-1, -1, 1, 1) & image.rect();
        for (int row = area.top(); row <= area.bottom(); row++) {
            uchar* pixel = image.scanLine(row) + 4 * area.left();
            for (int column = area.left(); column <= area.right(); column++, pixel += 4) {
                // All in pixels, from the middle of the key
                const float x = column + .5f - bounds.center().x(), y = row + .5f - bounds.center().y();
                const float overX = std::abs(x) - halfWidth + radius, overY = std::abs(y) - halfHeight + radius;
                const float outX = qMax(overX, 0.0f), outY = qMax(overY, 0.0f), corner = std::hypot(outX, outY);
                const float depth = radius - corner - qMin(qMax(overX, overY), 0.0f);
                const float coverage = qBound(0.0f, depth + .5f, 1.0f);
                if (coverage == 0) {
                    continue;
                }

                // The direction towards the nearest edge
                const bool sideways = overX > overY;
                const float edgeX = (corner > 0 ? outX / corner : sideways ? 1 : 0) * (x < 0 ? -1 : 1);
                const float edgeY = (corner > 0 ? outY / corner : sideways ? 0 : 1) * (y < 0 ? -1 : 1);
                // Larger pieces have rounder edges. This is in units for the radius of a key.
                const float inside = depth * 2.1f / radius;
                const float bend = 1 - smooth(inside / 1.9f), rim = 1 - smooth(inside / .38f);
                const float up = qMax(0.0f, -edgeY), down = qMax(0.0f, edgeY);
                if (glass) {
                    const float fromX = edgeX * bend * bend * 10 - .15f * x / unit;
                    const float fromY = edgeY * bend * bend * 10 - .15f * y / unit;
                    pixel[0] = toByte(.5f + fromX / k_Longest / 2);
                    pixel[1] = toByte(.5f + fromY / k_Longest / 2);
                    pixel[2] = toByte((rim * (.3f + 1.5f * up + .55f * down) + bend * down * .28f) / k_Strongest);
                }
                else {
                    pixel[0] = toByte(.5f + tilt / k_Longest / 2);
                    pixel[1] = toByte(bend * down * .45f);
                    pixel[2] = toByte(rim * up * .5f / k_Strongest);
                }
                pixel[3] = toByte(keys.at(i).strength / k_StrongestKey * coverage);
            }
        }
    }
    return image;
}
