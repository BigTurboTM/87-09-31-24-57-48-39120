// The ribbon of steel behind the first setup and the login screen, standing still where those
// start. The same as desktop/input/ribbon, but drawn without a graphics chip.
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static float ribbon_hash(float x, float y)
{
    float a = fmodf(x * 0.1031f, 1.0f), b = fmodf(y * 0.1031f, 1.0f), c = a;
    float add = a * (b + 33.33f) + b * (c + 33.33f) + c * (a + 33.33f);
    return fmodf((a + b + 2.0f * add) * (c + add), 1.0f);
}

static float ribbon_step(float from, float to, float x)
{
    x = fminf(fmaxf((x - from) / (to - from), 0.0f), 1.0f);
    return x * x * (3.0f - 2.0f * x);
}

// Fill a picture of w x h pixels. Sizes are measured in its height, which is 480 units.
static int ribbon_draw(uint32_t *out, int w, int h)
{
    enum { FOLDS = 7 };
    const float time = 37.0f * 0.115f, fold = 0.0018f, width = fold + 0.0009f, unit = 480.0f / h;
    struct { float y, tilt, face; } *folds = malloc(sizeof *folds * FOLDS * w);
    if (!folds) return 0;
    for (int i = 0; i < w; i++) {
        float x = (i + 0.5f) / h;
        for (int n = 0; n < FOLDS; n++) {
            float k = n / 6.0f, later = k * 1.05f;
            float a = 1.32f * x - time + later, b = 2.31f * x - 1.3f * time + later * 1.9f + 0.8f;
            float c = 3.9f * x - 1.7f * time + later * 3.1f + 2.1f;
            float slope = -0.150f * (0.62f * 1.32f * cosf(a) + 0.27f * 2.31f * cosf(b) + 0.11f * 3.9f * cosf(c));
            folds[i * FOLDS + n].y = 0.790f + 0.100f * (k - 0.5f) - 0.150f * (0.62f * sinf(a) + 0.27f * sinf(b) + 0.11f * sinf(c));
            folds[i * FOLDS + n].tilt = 1.0f / sqrtf(1.0f + slope * slope);
            folds[i * FOLDS + n].face = fminf(fmaxf(0.46f - 1.9f * slope, 0.0f), 1.0f);
        }
    }
    static const float high[3] = {0.176f, 0.186f, 0.200f}, low[3] = {0.098f, 0.104f, 0.113f};
    static const float shade[3] = {0.026f, 0.028f, 0.032f}, lit[3] = {0.470f, 0.492f, 0.522f};
    for (int j = 0; j < h; j++) {
        float y = (j + 0.5f) / h, down = ribbon_step(0.0f, 1.0f, y);
        for (int i = 0; i < w; i++) {
            float c[3];
            for (int p = 0; p < 3; p++) c[p] = high[p] + (low[p] - high[p]) * down;
            for (int n = 0; n < FOLDS; n++) {
                float d = (y - folds[i * FOLDS + n].y) * folds[i * FOLDS + n].tilt, face = folds[i * FOLDS + n].face;
                // Nothing of it is left this far above.
                if (d < -4.0f * width) continue;
                float cover = 0.38f * ribbon_step(-width, width, d) * expf(-fmaxf(d, 0.0f) / 0.17f);
                float edge = d < 4.0f * width ? 0.17f * (0.25f + face) * expf(-(d / width) * (d / width)) * fold / width : 0.0f;
                for (int p = 0; p < 3; p++)
                    c[p] += (shade[p] + (lit[p] - shade[p]) * face - c[p]) * cover + edge;
            }
            // A grain like fine snow.
            float x = (i + 0.5f) * unit, v = (j + 0.5f) * unit;
            float grain = (ribbon_hash(floorf(x * 2.5f), floorf(v * 2.5f)) - 0.5f) * 0.0385f;
            if (ribbon_hash(floorf(x * 1.25f) + 71.0f, floorf(v * 1.25f) + 71.0f) >= 0.978f) grain += 0.033f;
            uint32_t pixel = 0xFF;
            for (int p = 0; p < 3; p++)
                pixel = pixel << 8 | (uint32_t)(fminf(fmaxf(c[p] + grain, 0.0f), 1.0f) * 255.0f + 0.5f);
            *out++ = pixel;
        }
    }
    free(folds);
    return 1;
}

// The same picture again and again, for each new text.
static int ribbon(uint32_t *out, int w, int h)
{
    static uint32_t *kept;
    static int kept_w, kept_h;
    if (w != kept_w || h != kept_h) {
        free(kept);
        kept_w = kept_h = 0;
        kept = malloc((size_t)w * h * 4);
        if (!kept || !ribbon_draw(kept, w, h)) return 0;
        kept_w = w;
        kept_h = h;
    }
    memcpy(out, kept, (size_t)w * h * 4);
    return 1;
}
