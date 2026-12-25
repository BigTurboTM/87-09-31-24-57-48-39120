pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell

// All apps in one list. Its first row brings the letters back to look for one.
Deck.Plate {
  id: root

  Rectangle {
    id: search
    x: 8
    y: 8
    width: parent.width - 16
    height: 38
    radius: 10
    color: press.pressed ? Shell.PanelStyle.drawerHover : Shell.PanelStyle.controlHover
    Accessible.role: Accessible.Button
    Accessible.name: "Search apps"
    Accessible.onPressAction: Deck.State.show("find")

    Image {
      x: 13
      anchors.verticalCenter: parent.verticalCenter
      width: 18
      height: 18
      source: Shell.Theme.icon("search.svg")
      sourceSize: Qt.size(54, 54)
      opacity: 0.8
    }
    Text {
      x: 46
      anchors.verticalCenter: parent.verticalCenter
      text: "Search apps"
      color: Shell.Theme.colors.secondText
      font.family: Shell.Theme.fontFamily
      font.pixelSize: 15
    }
    MouseArea {
      id: press
      anchors.fill: parent
      onClicked: Deck.State.show("find")
    }
  }

  ListView {
    id: list
    x: 8
    y: search.y + search.height + 6
    width: parent.width - 16
    height: parent.height - y
    bottomMargin: 8
    clip: true
    boundsBehavior: Flickable.DragAndOvershootBounds
    model: ScriptModel { values: Deck.State.apps }
    onVisibleChanged: positionViewAtBeginning()
    delegate: Deck.Row {
      required property var modelData
      width: list.width
      label: modelData.name
      icon: Quickshell.iconPath(modelData.icon, "application-x-executable")
      note: Deck.State.isOpen(modelData) ? "Open" : ""
      onPicked: Deck.State.launch(modelData)
    }
  }
}
