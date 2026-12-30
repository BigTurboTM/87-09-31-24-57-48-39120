import QtQuick
import "." as Deck
import ".." as Shell

// A switch or button of the action center.
Deck.Plate {
  id: root
  property string label: ""
  property string note: ""
  property url icon
  property bool isSwitch: true
  property bool on: false
  // It can't be changed now.
  property bool stuck: false
  property bool current: false
  signal picked

  height: 84
  opacity: stuck ? 0.5 : 1
  Accessible.role: isSwitch ? Accessible.CheckBox : Accessible.Button
  Accessible.name: label
  Accessible.checked: on
  Accessible.onPressAction: if (!stuck) root.picked()

  Rectangle {
    anchors.fill: parent
    radius: root.radius
    color: Shell.PanelStyle.controlHover
    visible: press.pressed
  }
  Deck.Ring { visible: root.current }
  Image {
    x: 13
    y: 11
    width: 26
    height: 26
    source: root.icon
    sourceSize: Qt.size(78, 78)
  }
  Shell.Toggle {
    visible: root.isSwitch
    x: parent.width - width - 12
    y: 11
    checked: root.on
    enabled: false
  }
  Text {
    x: 14
    y: root.height - height - (note.visible ? 25 : 13)
    width: parent.width - 2 * x
    text: root.label
    elide: Text.ElideRight
    color: Shell.Theme.colors.text
    font.family: Shell.Theme.fontFamily
    font.weight: Shell.Look.chosenWeight
    font.pixelSize: Shell.Look.textSize
  }
  Text {
    id: note
    x: 14
    y: root.height - height - 10
    visible: root.note !== ""
    width: parent.width - 2 * x
    text: root.note
    elide: Text.ElideRight
    color: Shell.Theme.colors.secondText
    font.family: Shell.Theme.fontFamily
    font.pixelSize: Shell.Look.secondSize
  }
  MouseArea {
    id: press
    anchors.fill: parent
    enabled: !root.stuck
    onClicked: root.picked()
  }
}
