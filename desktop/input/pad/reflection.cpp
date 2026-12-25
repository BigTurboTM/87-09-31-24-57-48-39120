#include "reflection.h"

#include <cmath>

// What the largest value stands for. Same in fall.frag.
static constexpr float k_Furthest = .05f;

static float smooth(float x)
{
    return x * x * (3 - 2 * x);
}

// Always the same number from 0 to 1 for the same place
static float random(int x, int y)
{
    quint32 hash = (quint32)x * 374761393u + (quint32)y * 668265263u;
    hash = (hash ^ (hash >> 13)) * 1274126177u;
    return (hash ^ (hash >> 16)) / 4294967296.0f;
}

static float noise(float x, float y)
{
    int left = (int)std::floor(x), top = (int)std::floor(y);
    float across = smooth(x - left), down = smooth(y - top);
    float above = random(left, top) + (random(left + 1, top) - random(left, top)) * across;
    float below = random(left, top + 1) + (random(left + 1, top + 1) - random(left, top + 1)) * across;
    return above + (below - above) * down;
}

static int toByte(float share)
{
    return qBound(0, qRound((share / k_Furthest + 1) / 2 * 255), 255);
}

QImage Reflection::bend(QSize size, QSizeF units, float share)
{
    QImage image(size, QImage::Format_RGB32);
    const float toPicture = share / units.width();
    for (int y = 0; y < image.height(); y++) {
        const float down = (y + .5f) / size.height(), v = down * units.height();
        const float strength = 1 + 4 * down, apart = .8f + 2.2f * down;
        QRgb* line = (QRgb*)image.scanLine(y);
        for (int x = 0; x < size.width(); x++) {
            const float u = (x + .5f) / size.width() * units.width();
            const float wave = noise(u * .06f, v * .26f) - .5f + .35f * (noise(u * .1f, v * .7f) - .5f);
            line[x] = qRgb(toByte((wave * strength - apart) * toPicture),
                           toByte((wave * strength * .4f + apart) * toPicture), 0);
        }
    }
    return image;
}
