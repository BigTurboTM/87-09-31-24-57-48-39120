#pragma once

#include <QImage>
#include <QSizeF>

// How the picture above a keyboard shows on the keyboard, as if that were a street in the rain:
// upside down, drawn out into streaks that get softer with the distance, on ground that is dark
// between the lights.
//
// The shaders do that, all on the graphics chip: gather.frag blurs the picture downwards and fall.frag
// sideways. This is only the part that stays the same for every picture.
namespace Reflection
{
    // How far the ground moves each streak to the side, for two copies of it that soften it (red
    // and green). In shares of the picture's width, see k_Furthest. 'units' is the size of what the
    // light falls on, in hundredths of its narrow side, and 'share' the part of the picture's width
    // that is above it.
    QImage bend(QSize size, QSizeF units, float share);
}
