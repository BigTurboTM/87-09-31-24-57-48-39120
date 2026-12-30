pragma ComponentBehavior: Bound
import QtQuick
import Thor.Input

// The words that PadArea suggests. Only text, so that it stays in the background until
// it's wanted.
Item {
  id: root
  required property PadArea keyboard
  property real textSize
  property real padding: textSize / 2
  property color softInk: "#E0E2E6"
  property string fontFamily: "Inter"
  // On the strip, they fade as they come and go.
  opacity: keyboard.suggesting ? 1 : 0
  visible: opacity > 0
  Behavior on opacity {
    enabled: root.keyboard.hasStrip
    NumberAnimation { duration: 150 }
  }

  Repeater {
    model: root.keyboard.suggestions
    Text {
      id: suggestion
      required property var modelData
      required property int index
      x: modelData.x
      y: modelData.y
      width: modelData.width
      height: modelData.height
      leftPadding: root.padding
      rightPadding: root.padding
      text: modelData.label
      textFormat: Text.PlainText
      color: modelData.active ? "white" : root.softInk
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
      font.family: root.fontFamily
      font.weight: Font.Medium
      font.pixelSize: Math.max(1, Math.round(root.textSize))
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: 8
      Accessible.role: Accessible.Button
      Accessible.name: modelData.label

      Rectangle {
        visible: suggestion.index > 0
        x: -width / 2
        y: parent.height / 4
        width: Math.max(1, root.textSize / 20)
        height: parent.height / 2
        color: Qt.rgba(1, 1, 1, 0.2)
      }
    }
  }
  Text {
    visible: root.keyboard.refused
    x: root.keyboard.bar.x
    y: root.keyboard.bar.y
    width: root.keyboard.bar.width
    height: root.keyboard.bar.height
    text: "Not corrected. There is other text now."
    color: Qt.rgba(1, 1, 1, 0.8)
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    font.family: root.fontFamily
    font.pixelSize: Math.max(1, Math.round(root.textSize))
    fontSizeMode: Text.HorizontalFit
    minimumPixelSize: 8
  }
}
