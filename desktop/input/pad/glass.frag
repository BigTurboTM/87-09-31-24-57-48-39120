#version 440

// The reflection of the top screen on the ground of the bottom one, and the keys on it.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;        // In pixels
    float unit;       // A hundredth of the narrow side
    float glassKeys;  // 1 for glass, 0 for stones
    float shade;      // How much light is left for small text on it, from 0 to 1
    vec4 pane;        // The trackpad, a wide flat piece that shows the reflection clearly
    float paneRadius;
};

layout(binding = 1) uniform sampler2D streaks;
layout(binding = 2) uniform sampler2D glow;
layout(binding = 3) uniform sampler2D shape;

// Same in glassshape.cpp
const float LONGEST = 14.0, STRONGEST = 2.2, STRONGEST_KEY = 1.2;

// Light adds up in linear values. A square root is close enough to sRGB, and cheap.
vec3 light(vec4 c) { return c.rgb * c.rgb; }

float random(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

float grain(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(random(i), random(i + vec2(1, 0)), f.x),
               mix(random(i + vec2(0, 1)), random(i + vec2(1, 1)), f.x), f.y);
}

void main()
{
    vec2 at = qt_TexCoord0, p = at * size;
    vec3 wet = light(texture(streaks, at));

    // Wet asphalt is rough and swallows some light, a pane doesn't. The gaps between stones are
    // darker than those between glass.
    vec3 ground = wet * mix(0.5, 0.78, glassKeys) * (0.84 + 0.32 * grain(p / unit * 2.6));
    vec2 fromPane = abs(p - pane.xy - pane.zw / 2.0) - pane.zw / 2.0 + paneRadius;
    float paneDistance = length(max(fromPane, 0.0)) + min(max(fromPane.x, fromPane.y), 0.0) - paneRadius;
    ground = mix(ground, wet * 0.95, pane.z > 0.0 ? clamp(0.5 - paneDistance, 0.0, 1.0) : 0.0);

    vec4 s = texture(shape, at);
    float strength = s.a * STRONGEST_KEY;
    vec3 shine = light(texture(glow, at)) * s.z * STRONGEST;
    vec3 key;
    if (glassKeys > 0.5) {
        vec2 from = at + (s.xy - 0.5) * 2.0 * LONGEST * unit / size;
        key = mix(light(texture(streaks, from)), light(texture(glow, from)), 0.62) * strength + shine + 0.008;
    }
    else {
        vec2 from = at + vec2((s.x - 0.5) * 2.0 * LONGEST * unit / size.x, 0.0);
        key = light(texture(streaks, from)) * strength * (1.0 - s.y) + shine + 0.004;
    }

    // The weakest key has 0.85
    vec3 color = mix(ground, key, clamp(strength / 0.85, 0.0, 1.0));
    fragColor = vec4(sqrt(clamp(color, 0.0, 1.0)) * shade, 1.0) * qt_Opacity;
}
