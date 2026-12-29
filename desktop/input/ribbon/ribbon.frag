#version 440
#extension GL_GOOGLE_include_directive : require
#include "ribbon.glsl"

// The ribbon, with a grain like fine snow.

layout(location = 0) in vec2 at;
layout(location = 1) in vec4 y0;
layout(location = 2) in vec4 y1;
layout(location = 3) in vec4 slope0;
layout(location = 4) in vec4 slope1;
layout(location = 0) out vec4 fragColor;

void main()
{
    vec3 c = ribbon(y0, y1, slope0, slope1, at.y / high, 0.0, 0.0009);
    float grain = hash(floor(at * 2.5)), speck = hash(floor(at * 1.25) + 71.0);
    c += (grain - 0.5) * 0.0385 + step(0.978, speck) * 0.033;
    fragColor = vec4(c, 1.0) * qt_Opacity;
}
