pragma Singleton
import QtQuick

// The look of the whole system, in one place. Our panels read it as Look.panelRadius,
// or Shell.Look.panelRadius from a subfolder. fill.py puts the same values into the
// files of other programs, such as kdeglobals, so each one is a plain value on a line.
//
// "The picture is yours, the glass is ours." Windows of programs are acrylic: the
// blurred wallpaper under one dark grey. What floats is liquid glass, never on glass.
// 1 is about 0.16 mm on both screens.
QtObject {
  // Corners. Something inside a panel gets the panel's minus the space around it.
  readonly property int panelRadius: 16
  readonly property int menuRadius: 14
  readonly property int rowRadius: 10
  // Buttons and switches are capsules: half their height.

  // Sizes. Nothing to tap is under 34 wide and 40 high, whatever is drawn.
  readonly property int rowHeight: 40
  readonly property int buttonHeight: 36
  readonly property int gap: 8
  readonly property int focusWidth: 2

  // Text
  readonly property string font: "Inter"
  readonly property int titleSize: 20
  readonly property int textSize: 15
  readonly property int secondSize: 13
  // Only under an icon.
  readonly property int captionSize: 11
  readonly property int titleWeight: 600
  readonly property int textWeight: 400
  // What is chosen, and the main button.
  readonly property int chosenWeight: 600

  // Text colors. Never see-through ones.
  readonly property color text: "#FFFFFF"
  readonly property color secondOnGlass: "#D5DAD7"
  readonly property color secondOnGrey: "#D5DAD7"

  // On the black strip above the trackpad.
  readonly property color stripText: "#F5F7F5"
  readonly property color stripSecond: "#B7BEBB"
  readonly property color stripLine: "#6A7270"

  // Greys
  readonly property color glass: "#282829"
  readonly property color window: "#202022"
  readonly property color view: "#262628"
  readonly property color menu: "#2E2E30"
  readonly property color selection: "#747579"
  readonly property color folder: "#85878C"
  // Over the blurred wallpaper in the windows of programs. Less than 0.62 is hard to read
  // on a white wallpaper. niri's glass and Helium have the same grey: liquid.frag in
  // niri-glass.patch, ribbon/pane.frag, glass-bars in install-pond.sh and Helium's css.
  readonly property color acrylic: "#1A1D1C"
  readonly property real acrylicOpacity: 0.62

  // White on top of any of these: a row, a control, what is chosen in a list, then
  // focus or a press.
  readonly property color low: Qt.rgba(1, 1, 1, 0.08)
  readonly property color middle: Qt.rgba(1, 1, 1, 0.12)
  readonly property color chosen: Qt.rgba(1, 1, 1, 0.17)
  readonly property color high: Qt.rgba(1, 1, 1, 0.25)

  // The one main button of a view, and what is on.
  readonly property color main: "#FFFFFF"
  readonly property color mainText: "#1C1D1F"
  // Factory reset's button and errors, nothing else.
  readonly property color danger: "#FFB4AB"

  // Milliseconds: a press, coming and going, moving.
  readonly property int pressTime: 120
  readonly property int fadeTime: 200
  readonly property int moveTime: 300
  readonly property int ease: Easing.OutCubic
}
