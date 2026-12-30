import QtQuick
import Thor.Input

// What is written on a key: its letter, and its symbol small above it. A swipe pulls the
// symbol down in the letter's place, as on an iPad.
Item {
  id: root
  required property PadArea keyboard
  required property int index
  // The key, as PadArea tells it.
  required property var key
  required property bool lit
  property real letterSize
  property real symbolSize
  property real nameSize: symbolSize
  property color softInk: "#E0E2E6"
  property string fontFamily: "Inter"

  readonly property string label: keyboard.shift ? key.shifted : key.label
  readonly property string symbol: keyboard.shift ? key.shiftedSymbol : key.symbol
  readonly property bool hasSymbol: symbol !== "" && symbol !== label
  readonly property real swipe: hasSymbol ? keyboard.swipeOn(index, keyboard.revision) : 0
  readonly property color litInk: "#1D1D1F"

  Text {
    x: parent.width * 0.04
    y: root.hasSymbol ? (0.1 + 0.3 * root.swipe) * height : 0
    width: parent.width * 0.92
    height: parent.height
    opacity: 1 - root.swipe
    text: root.label
    textFormat: Text.PlainText
    color: root.lit ? root.litInk : "white"
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    font.family: root.fontFamily
    font.weight: Font.Medium
    font.pixelSize: Math.max(1, Math.round(root.key.named ? root.nameSize : root.letterSize * (1 - 0.4 * root.swipe)))
    fontSizeMode: Text.HorizontalFit
    minimumPixelSize: 8
  }
  Text {
    visible: root.hasSymbol
    y: -0.27 * height * (1 - root.swipe)
    width: parent.width
    height: parent.height
    text: root.symbol
    textFormat: Text.PlainText
    color: root.lit ? root.litInk : root.softInk
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    font.family: root.fontFamily
    font.weight: Font.Medium
    font.pixelSize: Math.max(1, Math.round(root.symbolSize + (root.letterSize - root.symbolSize) * root.swipe))
  }
}
