// A ribbon of steel that waves over dark metal, in one light from the upper left. The
// installer draws the same one.

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float time;    // In seconds
    float high;    // Of the whole picture. Sizes are the same as in QML
    vec2 origin;   // Where this item is in the picture
    vec2 size;     // Of this item
    float radius;  // Of its corners
    float lift;    // How much lighter the glass is
};

const float FOLD = 0.0018;

// 1 at 0 and next to nothing beyond 3. Some chips can't take exp() of anything far below 0.
float bell(float x) { return exp(-min(x * x, 40.0)); }

float hash(vec2 p)
{
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

void fold(inout vec3 c, float y, float slope, float at, float width)
{
    float d = (at - y) / sqrt(1.0 + slope * slope);
    float face = clamp(0.46 - 1.9 * slope, 0.0, 1.0);
    c = mix(c, mix(vec3(0.026, 0.028, 0.032), vec3(0.470, 0.492, 0.522), face),
            0.38 * smoothstep(-width, width, d) * exp(-max(d, 0.0) / 0.17));
    c += 0.17 * (0.25 + face) * bell(d / width) * FOLD / width;
}

// The picture at this height, where its folds are at `y` with these slopes. Its height
// is 1. `aside` is how far to look to the side of there.
vec3 ribbon(vec4 y0, vec4 y1, vec4 slope0, vec4 slope1, float at, float aside, float soft)
{
    vec3 c = mix(vec3(0.176, 0.186, 0.200), vec3(0.098, 0.104, 0.113), smoothstep(0.0, 1.0, at));
    y0 += slope0 * aside;
    y1 += slope1 * aside;
    float width = FOLD + soft;
    for (int i = 0; i < 4; i++)
        fold(c, y0[i], slope0[i], at, width);
    for (int i = 0; i < 3; i++)
        fold(c, y1[i], slope1[i], at, width);
    return c;
}
