#pragma once

#include <QImage>
#include <QList>

// How the picture above a keyboard shows on the keyboard, as if that were a street in the rain:
// upside down, drawn out into streaks that get softer with the distance, on ground that is dark
// between the lights.
//
// All of it is soft, so it is worked out at a low resolution and enlarged.
class Reflection
{
public:
    // The size that pictures are handed in at
    static constexpr int k_SourceWidth = 96, k_SourceHeight = 54;

    Reflection();

    // A picture in the size and format that follow() takes. A neutral grey if there is none.
    static QImage source(const QImage& picture);

    // Tells what the light falls on. Sizes are in units, a hundredth of the narrow side.
    // 'share' is the part of the picture's width that is above it.
    void setPlace(float unitsWide, float unitsHigh, float share);

    // Moves the light towards a picture from source(), or on towards the last one if it's null.
    // A step of 1 is all the way. Returns false if nothing changed that can be seen.
    bool follow(const QImage& source, float step);

    // Works out the two pictures below
    void render();

    const QImage& streaks() const { return m_Streaks; }
    // Softer, for what shines through the keys
    const QImage& glow() const { return m_Glow; }

private:
    void renderStreaks();
    void renderGlow();
    float place(float across) const;
    void gather(float around, float blur);
    void soften(float share);
    float blend(int column, int channel, float part) const;

    QImage m_Last;
    // The picture in linear light, three values per pixel. It follows the real one with a short delay.
    QList<float> m_Picture, m_Target;
    QList<float> m_Row;
    bool m_HasPicture = false;

    // How far each streak pixel is moved to the side, in pixels of the picture. Two copies soften the streak.
    QList<float> m_First, m_Second;
    float m_UnitsWide = 0, m_UnitsHigh = 0, m_Share = 1;

    QImage m_Streaks, m_Glow;
};
