#version 440
#extension GL_GOOGLE_include_directive : require
#include "ribbon.glsl"

// A pane of our liquid glass over the ribbon, which it bends at its edges.

layout(location = 0) in vec2 at;
layout(location = 1) in vec4 y0;
layout(location = 2) in vec4 y1;
layout(location = 3) in vec4 slope0;
layout(location = 4) in vec4 slope1;
layout(location = 0) out vec4 fragColor;

vec3 behind(vec2 bent)
{
    return ribbon(y0, y1, slope0, slope1, (at.y + bent.y) / high, bent.x / high, 0.004);
}

void main()
{
    vec2 middle = 0.5 * size, q = at - origin - middle;
    float round = min(min(middle.x, middle.y), radius);
    vec2 aq = abs(q) - middle, a = aq + round;
    float d = min(max(a.x, a.y), 0.0) + length(max(a, vec2(0.0))) - round;
    float bevel = min(17.0, middle.y), k = clamp(1.0 + d / bevel, 0.0, 1.0);
    vec2 n = normalize(max(aq + max(round, bevel + 1.0), vec2(0.001))) * vec2(q.x < 0.0 ? -1.0 : 1.0, q.y < 0.0 ? -1.0 : 1.0);
    vec2 bent = -n * 36.0 * (1.0 - sqrt(max(1.0 - k * k, 0.0)));
    vec3 c = behind(bent);
    // Colors bend a little differently.
    if (k > 0.0) {
        c.r = behind(bent * 0.88).r;
        c.b = behind(bent * 1.12).b;
    }
    // White is dimmed the most, so that white text can always be read.
    c = mix(c * (1.0 - 0.2 * c), vec3(0.102, 0.114, 0.110), 0.62);
    // A thin line of light on the edges toward and away from the light.
    float facing = dot(n, vec2(-0.53, -0.848)), line = clamp(1.0 + (d + 0.9) * 0.9, 0.0, 1.0);
    c += line * (0.07 + (facing > 0.0 ? 0.42 : 0.24) * facing * facing) + k * k * k * 0.05 * (0.6 + facing);
    c += lift;
    fragColor = vec4(c, 1.0) * clamp(0.5 - d * 2.5, 0.0, 1.0) * qt_Opacity;
}
