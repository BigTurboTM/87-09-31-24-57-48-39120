#pragma once

// Where the keyboard and trackpad on the bottom screen send their input
class PadOutput
{
public:
    enum Button { Left, Middle, Right };

    virtual ~PadOutput() = default;

    virtual void key(int vk, bool down) = 0;
    // In pixels of the screen above
    virtual void moveMouse(int deltaX, int deltaY) = 0;
    virtual void mouseButton(Button button, bool down) = 0;
    // In 120ths of a wheel click
    virtual void scroll(int amount) = 0;
    virtual void scrollSideways(int amount) = 0;
};
