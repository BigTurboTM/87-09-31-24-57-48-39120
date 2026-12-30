import QtQuick
import Quickshell.Widgets
import ".." as Shell

// One app or command in a list. As high as a finger needs, and no higher.
Rectangle {
  id: root
  property string label: ""
  // The icon of an app, or one of our line icons.
  property url icon
  property bool isApp: true
  property string note: ""
  // Enter picks this one.
  property bool current: false
  signal picked

  implicitHeight: Shell.Look.rowHeight
  radius: Shell.Look.rowRadius
  color: press.pressed ? Shell.PanelStyle.drawerHover : current ? Shell.PanelStyle.controlHover : "transparent"
  Accessible.role: Accessible.Button
  Accessible.name: label
  Accessible.onPressAction: root.picked()

  Item {
    id: picture
    x: 10
    anchors.verticalCenter: parent.verticalCenter
    width: 24
    height: 24
    IconImage {
      anchors.fill: parent
      visible: root.isApp
      source: root.isApp ? root.icon : ""
    }
    Image {
      anchors.centerIn: parent
      visible: !root.isApp
      width: 18
      height: 18
      source: root.isApp ? "" : root.icon
      sourceSize: Qt.size(54, 54)
      opacity: 0.9
    }
  }
  Text {
    x: 46
    width: note.x - x - 8
    anchors.verticalCenter: parent.verticalCenter
    text: root.label
    textFormat: Text.PlainText
    elide: Text.ElideRight
    color: Shell.Theme.colors.text
    font.family: Shell.Theme.fontFamily
    font.weight: Shell.Look.textWeight
    font.pixelSize: Shell.Look.textSize
  }
  Text {
    id: note
    x: parent.width - width - 12
    anchors.verticalCenter: parent.verticalCenter
    text: root.note
    color: Shell.Theme.colors.secondText
    font.family: Shell.Theme.fontFamily
    font.pixelSize: Shell.Look.secondSize
  }
  MouseArea {
    id: press
    anchors.fill: parent
    onClicked: root.picked()
  }
}
