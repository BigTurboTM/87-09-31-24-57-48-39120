#version 440
#extension GL_GOOGLE_include_directive : require
#include "ribbon.glsl"

// Where the seven folds are and how steep, at one of many points across the item. Between
// them, straight lines are close enough, so that no pixel has to work out waves.

layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 at;
layout(location = 1) out vec4 y0;
layout(location = 2) out vec4 y1;
layout(location = 3) out vec4 slope0;
layout(location = 4) out vec4 slope1;
out gl_PerVertex { vec4 gl_Position; };

// They share one wave, each a little later than the one before, so that the ribbon twists
// where they meet. Its parts all go the same way. The longer one is, the more it weighs.
void folds(vec4 number, float x, out vec4 y, out vec4 slope)
{
    vec4 k = number / 6.0, later = k * 1.05;
    float t = time * 0.115;
    vec4 a = 1.32 * x - t + later, b = 2.31 * x - 1.3 * t + later * 1.9 + 0.8, c = 3.9 * x - 1.7 * t + later * 3.1 + 2.1;
    y = 0.790 + 0.100 * (k - 0.5) - 0.150 * (0.62 * sin(a) + 0.27 * sin(b) + 0.11 * sin(c));
    slope = -0.150 * (0.62 * 1.32 * cos(a) + 0.27 * 2.31 * cos(b) + 0.11 * 3.9 * cos(c));
}

void main()
{
    at = origin + qt_MultiTexCoord0 * size;
    folds(vec4(0, 1, 2, 3), at.x / high, y0, slope0);
    folds(vec4(4, 5, 6, 6), at.x / high, y1, slope1);
    gl_Position = qt_Matrix * qt_Vertex;
}
