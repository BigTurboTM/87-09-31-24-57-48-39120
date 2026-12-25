#version 440

// The second step of the reflection: how what gather.frag gathered falls on the ground. It gives the
// streaks, and a softer glow for what shines through the keys.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float share;       // The part of the picture's width that is above the ground
    vec2 blur;         // Its square next to the picture and at the far end, in shares of the picture's width
    vec3 strength;     // Next to the picture, at the far end, and how fast it changes
    float saturation;
    float wet;         // 1 for ground that moves the light and is dark between the lights, or 0
};

layout(binding = 1) uniform sampler2D rows;
layout(binding = 2) uniform sampler2D bend;

const vec3 LIGHT = vec3(0.2126, 0.7152, 0.0722);
// White letters stay easy to read on light up to this strength: 4.5 to 1
const float LETTER_LIMIT = 0.17;
// Same in reflection.cpp
const float FURTHEST = 0.05;
const int TAPS = 5;

vec3 row(float x)
{
    vec3 c = texture(rows, vec2(x, qt_TexCoord0.y)).rgb;
    return c * c;
}

// Dimmed white and pale yellow turn grey and olive, so bright places take some color from the rest of
// the row.
vec3 tinted(float x, vec3 average)
{
    vec3 c = row(x);
    float own = dot(c, LIGHT);
    float most = max(c.r, max(c.g, c.b)), least = min(c.r, min(c.g, c.b));
    float pale = least / (most + 1e-4);
    return mix(c, average * own, 0.75 * smoothstep(0.12, 0.55, own) * smoothstep(0.0, 1.0, pale * 3.0));
}

void main()
{
    vec3 average = vec3(0.0);
    for (int i = 0; i < 16; i++)
        average += row((float(i) + 0.5) / 16.0);
    average /= dot(average, LIGHT) + 1e-3;

    float down = qt_TexCoord0.y, across = 0.5 + (qt_TexCoord0.x - 0.5) * share;
    vec2 aside = wet * (texture(bend, qt_TexCoord0).rg * 2.0 - 1.0) * FURTHEST;
    // Weighed so that the blur is two steps wide.
    float space = sqrt(mix(blur.x, blur.y, down)) / 2.0;
    vec3 color = vec3(0.0);
    float weights = 0.0;
    for (int i = -TAPS; i <= TAPS; i++) {
        float weight = exp(-float(i * i) / 8.0), at = across + float(i) * space;
        color += weight * (tinted(at + aside.x, average) + tinted(at + aside.y, average)) / 2.0;
        weights += weight;
    }
    color /= weights;

    // Stronger and brighter, but never brighter than the letters on it allow.
    float light = dot(color, LIGHT);
    float force = mix(strength.x, strength.y, pow(down, strength.z));
    force *= mix(1.0, 0.35 + 1.15 * smoothstep(0.0, 0.45, light), wet);
    color = max(vec3(0.0), light + (color - light) * mix(saturation, 0.8, smoothstep(0.35, 0.9, light))) * force;
    color = color / (1.0 + dot(color, LIGHT) / LETTER_LIMIT) + 0.005;
    fragColor = vec4(pow(min(color, 1.0), vec3(1.0 / 2.2)), 1.0);
}
