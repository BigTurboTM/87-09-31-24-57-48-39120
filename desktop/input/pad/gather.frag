#version 440

// The first step of the reflection: every row is a soft average of the picture's rows around the
// height that shows there, from the picture's lower edge upwards. In square roots of linear light,
// which keeps the dark values apart.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float reach;     // How much of the picture's height shows
    float nearBlur;  // Shares of the picture's height, next to the picture
    float farBlur;   // and at the far end
};

layout(binding = 1) uniform sampler2D picture;

const int TAPS = 10;

void main()
{
    float down = qt_TexCoord0.y, blur = mix(nearBlur, farBlur, down);
    vec3 sum = vec3(0.0);
    float weights = 0.0;
    for (int i = -TAPS; i <= TAPS; i++) {
        float far = 2.2 * float(i) / float(TAPS), weight = exp(-far * far / 2.0);
        // Each is already an average of the picture around it, as this is drawn so much smaller.
        vec2 at = vec2(qt_TexCoord0.x, 1.0 - down * reach + far * blur);
        sum += weight * pow(texture(picture, at).rgb, vec3(2.2));
        weights += weight;
    }
    fragColor = vec4(sqrt(sum / weights), 1.0);
}
