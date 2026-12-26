#pragma once

#include <QImage>
#include <QList>
#include <QRectF>

// What glass.frag needs to know about the keys on the reflecting ground. They are either
// frosted glass that bends what is under it, or paving stones that are as wet as the ground.
namespace GlassShape
{
    struct Key
    {
        QRectF bounds;
        // Less than 1 for keys that matter less
        float strength;
        // Of its corners
        float radius;
    };

    // For every pixel of a key: where its light comes from, across (red) and down (green), how
    // strongly its edge shines (blue), and the key's strength (alpha). Alpha is 0 where there is no
    // key. A stone is flat, so it only moves the light across, and green is how dark it gets instead.
    //
    // These are numbers and not colors, although the format says otherwise: it's the one that Qt
    // hands to the shader unchanged.
    QImage render(QSize size, const QList<Key>& keys, float unit, bool glass);
}
