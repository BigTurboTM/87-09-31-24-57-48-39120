import QtQuick
import ".." as Shell

// A button as high as a finger needs: words, or a sign in a circle.
Item {
  id: root
  property string label: ""
  property url icon
  // What it does, if it has no words.
  property string purpose: label
  // The one that finishes what the window is for.
  property bool main: false
  property bool current: false
  signal clicked

  implicitWidth: icon.toString() ? 36 : Math.max(72, words.implicitWidth + 36)
  implicitHeight: Shell.Look.buttonHeight
  opacity: enabled ? 1 : 0.4
  Accessible.role: Accessible.Button
  Accessible.name: purpose
  Accessible.onPressAction: clicked()

  Rectangle {
    anchors.fill: parent
    radius: height / 2
    color: root.main ? Shell.Look.main
        : press.pressed ? Shell.Look.high : Shell.Look.middle
    opacity: root.main && press.pressed ? 0.8 : 1
    Behavior on color { ColorAnimation { duration: Shell.Look.pressTime } }
  }
  // Beside a white button, not on it.
  Rectangle {
    visible: root.current
    anchors.fill: parent
    anchors.margins: -4
    radius: height / 2
    color: "transparent"
    border.width: Shell.Look.focusWidth
    border.color: Shell.Look.main
  }
  Text {
    id: words
    anchors.centerIn: parent
    text: root.label
    textFormat: Text.PlainText
    color: root.main ? Shell.Look.mainText : Shell.Look.text
    font.family: Shell.Look.font
    font.pixelSize: Shell.Look.textSize
    font.weight: root.main ? Shell.Look.chosenWeight : Shell.Look.textWeight
  }
  Image {
    anchors.centerIn: parent
    width: 20
    height: 20
    source: root.icon
    sourceSize: Qt.size(60, 60)
  }
  MouseArea {
    id: press
    anchors.fill: parent
    // 40 high for a finger.
    anchors.margins: -2
    onClicked: root.clicked()
  }
}
