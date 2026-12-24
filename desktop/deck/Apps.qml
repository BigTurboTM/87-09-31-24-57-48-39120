pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Widgets
import "." as Deck
import ".." as Shell

Shell.Card {
  id: root

  GridView {
    id: grid
    readonly property int columns: Math.max(1, Math.floor(width / 88))
    anchors.fill: parent
    anchors.margins: 8
    clip: true
    cellWidth: Math.floor(width / columns)
    cellHeight: 86
    boundsBehavior: Flickable.DragAndOvershootBounds
    model: ScriptModel {
      values: DesktopEntries.applications.values.filter(app => !app.noDisplay)
          .sort((a, b) => a.name.localeCompare(b.name))
    }

    delegate: Item {
      id: tile
      required property var modelData
      width: grid.cellWidth
      height: grid.cellHeight
      Accessible.role: Accessible.Button
      Accessible.name: modelData.name
      Accessible.onPressAction: Deck.State.launch(modelData)

      Rectangle {
        anchors.fill: parent
        anchors.margins: 2
        radius: 12
        color: Shell.PanelStyle.controlHover
        opacity: press.pressed ? 1 : 0
        Behavior on opacity { Shell.HoverAnimation {} }
      }

      Item {
        anchors.fill: parent
        scale: press.pressed ? 0.94 : 1
        Behavior on scale { Shell.HoverAnimation {} }

        IconImage {
          anchors.horizontalCenter: parent.horizontalCenter
          y: 9
          implicitSize: 46
          asynchronous: true
          source: Quickshell.iconPath(tile.modelData.icon, "application-x-executable")
        }

        Text {
          x: 5
          y: 61
          width: parent.width - 10
          text: tile.modelData.name
          textFormat: Text.PlainText
          color: Shell.Theme.colors.text
          horizontalAlignment: Text.AlignHCenter
          elide: Text.ElideRight
          font.family: Shell.Theme.fontFamily
          font.weight: Font.Medium
          font.pixelSize: 12
        }
      }

      MouseArea {
        id: press
        anchors.fill: parent
        onClicked: Deck.State.launch(tile.modelData)
      }
    }
  }
}
