#include "reflection.h"

#include <algorithm>
#include <array>
#include <cmath>

static constexpr int k_Width = 96, k_MaxHeight = 240;
static constexpr int k_GlowWidth = 32, k_GlowHeight = 48;
static constexpr int k_RowSize = 3 * Reflection::k_SourceWidth;

// Shares of the picture's height that the light blurs over, next to the picture and at the far end
static constexpr float k_NearBlur = .065f, k_FarBlur = .16f, k_GlowBlur = .2f;
// How much of the picture's height the keyboard shows. The glow only comes from its lower part.
static constexpr float k_StreakReach = .94f, k_GlowReach = .75f;
static constexpr float k_GlowSideBlur = .085f;
// White letters stay easy to read on light up to this strength: 4.5 to 1
static constexpr float k_LetterLimit = .17f;
static constexpr float k_Red = .2126f, k_Green = .7152f, k_Blue = .0722f;
// A change of a picture that nobody sees in its glow, as the average over all of its values from 0 to 255
static constexpr float k_Seen = .35f;

static float toLinear(int value)
{
    static const std::array<float, 256> s_Linear = []() {
        std::array<float, 256> table;
        for (int i = 0; i < 256; i++) {
            table[i] = std::pow(i / 255.0f, 2.2f);
        }
        return table;
    }();
    return s_Linear[value];
}

static int encode(float linear)
{
    // The index is a square root, which spreads the dark values out
    static const std::array<int, 1025> s_Encoded = []() {
        std::array<int, 1025> table;
        for (int i = 0; i < 1025; i++) {
            table[i] = qRound(255 * std::pow(i / 1024.0, 2 / 2.2));
        }
        return table;
    }();
    return s_Encoded[linear >= 1 ? 1024 : (int)(std::sqrt(qMax(linear, 0.0f)) * 1024 + .5f)];
}

static float smooth(float x)
{
    x = qBound(0.0f, x, 1.0f);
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

static int clampColumn(float at)
{
    return at <= 0 ? 0 : qMin(Reflection::k_SourceWidth - 1, (int)at);
}

static float part(float at)
{
    return at <= 0 || at >= Reflection::k_SourceWidth - 1 ? 0 : at - (int)at;
}

// Makes a color stronger and brighter, but never brighter than the letters on it allow
static QRgb strongColor(float r, float g, float b, float saturation, float strength)
{
    constexpr float k_Least = .005f;
    float light = k_Red * r + k_Green * g + k_Blue * b;
    saturation += (.8f - saturation) * smooth((light - .35f) / .55f);
    r = qMax(0.0f, light + (r - light) * saturation) * strength;
    g = qMax(0.0f, light + (g - light) * saturation) * strength;
    b = qMax(0.0f, light + (b - light) * saturation) * strength;
    float dim = 1 / (1 + (k_Red * r + k_Green * g + k_Blue * b) / k_LetterLimit);
    return qRgb(encode(r * dim + k_Least), encode(g * dim + k_Least), encode(b * dim + k_Least));
}

Reflection::Reflection()
    : m_Picture(k_RowSize * k_SourceHeight, 0),
      m_Target(k_RowSize * k_SourceHeight, 0),
      m_Row(k_RowSize + 3, 0),
      m_Glow(k_GlowWidth, k_GlowHeight, QImage::Format_RGB32)
{
}

QImage Reflection::source(const QImage& picture)
{
    if (picture.isNull()) {
        QImage grey(k_SourceWidth, k_SourceHeight, QImage::Format_RGB32);
        grey.fill(QColor(0x3A, 0x3D, 0x44));
        return grey;
    }
    return picture.scaled(k_SourceWidth, k_SourceHeight, Qt::IgnoreAspectRatio, Qt::SmoothTransformation)
                  .convertToFormat(QImage::Format_RGB32);
}

void Reflection::setPlace(float unitsWide, float unitsHigh, float share)
{
    if (unitsWide <= 0 || unitsHigh <= 0 ||
            (unitsWide == m_UnitsWide && unitsHigh == m_UnitsHigh && share == m_Share)) {
        return;
    }
    m_UnitsWide = unitsWide;
    m_UnitsHigh = unitsHigh;
    m_Share = share;

    int height = qBound(8, qRound(k_Width * unitsHigh / unitsWide), k_MaxHeight);
    m_First.resize(k_Width * height);
    m_Second.resize(k_Width * height);
    m_Streaks = QImage(k_Width, height, QImage::Format_RGB32);
    float toPicture = share * k_SourceWidth / unitsWide;
    for (int y = 0; y < height; y++) {
        float down = (y + .5f) / height, v = down * unitsHigh;
        float strength = 1 + 4 * down, apart = .8f + 2.2f * down;
        for (int x = 0; x < k_Width; x++) {
            float u = (x + .5f) / k_Width * unitsWide;
            float wave = noise(u * .06f, v * .26f) - .5f + .35f * (noise(u * .1f, v * .7f) - .5f);
            m_First[y * k_Width + x] = (wave * strength - apart) * toPicture;
            m_Second[y * k_Width + x] = (wave * strength * .4f + apart) * toPicture;
        }
    }
}

bool Reflection::follow(const QImage& source, float step)
{
    if (!source.isNull()) {
        qint64 difference = 0;
        for (int y = 0; m_HasPicture && y < k_SourceHeight; y++) {
            const uchar* now = source.constScanLine(y);
            const uchar* before = m_Last.constScanLine(y);
            for (int i = 0; i < 4 * k_SourceWidth; i++) {
                difference += std::abs(now[i] - before[i]);
            }
        }
        if (!m_HasPicture || difference > k_Seen * m_Target.size()) {
            m_Last = source;
            float* target = m_Target.data();
            for (int y = 0; y < k_SourceHeight; y++) {
                const QRgb* line = (const QRgb*)source.constScanLine(y);
                for (int x = 0; x < k_SourceWidth; x++) {
                    *target++ = toLinear(qRed(line[x]));
                    *target++ = toLinear(qGreen(line[x]));
                    *target++ = toLinear(qBlue(line[x]));
                }
            }
        }
    }

    float share = m_HasPicture ? step : 1, furthest = 0;
    m_HasPicture = true;
    float* picture = m_Picture.data();
    const float* target = m_Target.constData();
    for (int i = 0; i < m_Picture.size(); i++) {
        float way = target[i] - picture[i];
        furthest = qMax(furthest, std::abs(way));
        picture[i] += way * share;
    }
    return furthest > .004f;
}

void Reflection::render()
{
    if (!m_Streaks.isNull()) {
        renderStreaks();
        renderGlow();
    }
}

void Reflection::renderStreaks()
{
    const int height = m_Streaks.height();
    for (int y = 0; y < height; y++) {
        float down = (y + .5f) / height;
        gather(1 - down * k_StreakReach, k_NearBlur + (k_FarBlur - k_NearBlur) * down);
        for (int i = 0; i < 4; i++) {
            soften(.1f + .5f * down);
        }
        float strength = 1.5f + (.42f - 1.5f) * std::pow(down, .7f);
        QRgb* line = (QRgb*)m_Streaks.scanLine(y);
        for (int x = 0; x < k_Width; x++) {
            float at = place((x + .5f) / k_Width);
            float a = at + m_First.at(y * k_Width + x), b = at + m_Second.at(y * k_Width + x);
            float color[3];
            for (int channel = 0; channel < 3; channel++) {
                color[channel] = .5f * (blend(clampColumn(a), channel, part(a)) + blend(clampColumn(b), channel, part(b)));
            }
            float light = k_Red * color[0] + k_Green * color[1] + k_Blue * color[2];
            // Wet ground is dark between the lights
            line[x] = strongColor(color[0], color[1], color[2], 1.4f, strength * (.35f + 1.15f * smooth(light / .45f)));
        }
    }
}

void Reflection::renderGlow()
{
    for (int y = 0; y < k_GlowHeight; y++) {
        float down = (y + .5f) / k_GlowHeight;
        gather(1 - down * k_GlowReach, k_GlowBlur);
        float strength = 2.6f + (.3f - 2.6f) * std::sqrt(down);
        QRgb* line = (QRgb*)m_Glow.scanLine(y);
        for (int x = 0; x < k_GlowWidth; x++) {
            float at = place((x + .5f) / k_GlowWidth), weights = 0;
            float color[3] = {};
            for (int i = -5; i <= 5; i++) {
                float weight = std::exp(-i * i / 8.0f);
                int column = clampColumn(at + i * k_GlowSideBlur * k_SourceWidth / 2);
                for (int channel = 0; channel < 3; channel++) {
                    color[channel] += weight * m_Row.at(3 * column + channel);
                }
                weights += weight;
            }
            line[x] = strongColor(color[0] / weights, color[1] / weights, color[2] / weights, 1.6f, strength);
        }
    }
}

// From 0 to 1 across the keyboard to a column of the picture
float Reflection::place(float across) const
{
    return (.5f + (across - .5f) * m_Share) * k_SourceWidth - .5f;
}

// Between a column and the next one
float Reflection::blend(int column, int channel, float part) const
{
    float value = m_Row.at(3 * column + channel);
    return value + (m_Row.at(3 * column + 3 + channel) - value) * part;
}

// Averages rows of the picture into m_Row, around a height from 0 to 1
void Reflection::gather(float around, float blur)
{
    float* row = m_Row.data();
    std::fill(row, row + m_Row.size(), 0.0f);
    float center = around * k_SourceHeight - .5f, sigma = blur * k_SourceHeight, weights = 0;
    for (int y = qRound(center - 2.2f * sigma); y <= center + 2.2f * sigma; y++) {
        float distance = (y - center) / sigma, weight = std::exp(-distance * distance / 2);
        const float* from = m_Picture.constData() + qBound(0, y, k_SourceHeight - 1) * k_RowSize;
        for (int i = 0; i < k_RowSize; i++) {
            row[i] += weight * from[i];
        }
        weights += weight;
    }

    float r = 0, g = 0, b = 0;
    for (int i = 0; i < k_RowSize; i += 3) {
        r += row[i] /= weights;
        g += row[i + 1] /= weights;
        b += row[i + 2] /= weights;
    }
    // Dimmed white and pale yellow turn grey and olive, so bright places take some color from the rest of the row
    float light = k_Red * r + k_Green * g + k_Blue * b + 1e-4f;
    for (int i = 0; i < k_RowSize; i += 3) {
        float own = k_Red * row[i] + k_Green * row[i + 1] + k_Blue * row[i + 2];
        float most = std::max({ row[i], row[i + 1], row[i + 2] }), least = std::min({ row[i], row[i + 1], row[i + 2] });
        float pale = least / (most + 1e-4f);
        float mix = .75f * smooth((own - .12f) / .43f) * smooth(pale * 3), scale = own / light;
        row[i] += (r * scale - row[i]) * mix;
        row[i + 1] += (g * scale - row[i + 1]) * mix;
        row[i + 2] += (b * scale - row[i + 2]) * mix;
    }
    std::copy(row + k_RowSize - 3, row + k_RowSize, row + k_RowSize);
}

// Blurs m_Row sideways. The share goes to the neighbors.
void Reflection::soften(float share)
{
    float* row = m_Row.data();
    for (int channel = 0; channel < 3; channel++) {
        float before = row[channel];
        for (int i = channel; i < k_RowSize; i += 3) {
            float now = row[i];
            row[i] = now + ((before + row[i + 3]) / 2 - now) * share;
            before = now;
        }
        row[k_RowSize + channel] = row[k_RowSize - 3 + channel];
    }
}
