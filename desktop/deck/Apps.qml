pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell

// All apps in one list. Its first row brings the letters back to look for one.
Deck.Plate {
  id: root
  // Where the controller is. The search is before the first app.
  property int at: 0
  onVisibleChanged: at = 0

  Connections {
    target: Deck.State
    enabled: root.visible
    function onPressed(code) {
      const by = {[Deck.State.keyUp]: -1, [Deck.State.keyDown]: 1, [Deck.State.keyLeft]: -6, [Deck.State.keyRight]: 6}[code];
      if (by) {
        root.at = Math.max(by === -1 ? -1 : 0, Math.min(list.count - 1, root.at + by));
        if (root.at > 0) list.positionViewAtIndex(root.at, ListView.Contain);
        else list.positionViewAtBeginning();
      } else if (code === Deck.State.keyEnter) {
        if (root.at < 0) Deck.State.show("find");
        else if (Deck.State.apps[root.at]) Deck.State.launch(Deck.State.apps[root.at]);
      }
    }
    function onTurned(dy) {
      list.contentY = Math.max(list.originY,
          Math.min(Math.max(list.originY, list.originY + list.contentHeight + list.bottomMargin - list.height), list.contentY + dy));
    }
  }

  Rectangle {
    id: search
    x: 8
    y: 8
    width: parent.width - 16
    height: Shell.Look.rowHeight
    radius: Shell.Look.rowRadius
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
      font.pixelSize: Shell.Look.textSize
    }
    Deck.Ring { visible: Deck.State.guided && root.at < 0 }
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
      id: row
      required property var modelData
      required property int index
      width: list.width
      label: modelData.name
      icon: Quickshell.iconPath(modelData.icon, "application-x-executable")
      note: Deck.State.isOpen(modelData) ? "Open" : ""
      current: Deck.State.guided && index === root.at
      onPicked: Deck.State.launch(modelData)
      Deck.Ring { visible: row.current }
    }
  }
}
