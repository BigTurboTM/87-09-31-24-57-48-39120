pragma ComponentBehavior: Bound
import QtQuick
import "." as Deck
import ".." as Shell

// What was typed, as dots, and the digits.
Item {
  id: root
  readonly property var account: Deck.Account
  implicitWidth: 3 * 76 + 2 * 8
  implicitHeight: 52 + 4 * 54 + 3 * 8

  Row {
    id: dots
    anchors.horizontalCenter: parent.horizontalCenter
    y: 12
    spacing: 14
    Repeater {
      // The least that it takes is there from the start.
      model: Math.max(root.account.least, Math.min(root.account.typed.length, 12))
      delegate: Rectangle {
        required property int index
        width: 12; height: 12; radius: 6
        color: index < root.account.typed.length ? Shell.PanelStyle.accent : "transparent"
        border.width: 1.5; border.color: Qt.alpha(Shell.PanelStyle.accent, index < root.account.typed.length ? 1 : 0.4)
      }
    }
  }
  Grid {
    y: 52
    columns: 3
    spacing: 8
    Repeater {
      model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "erase", "0", "enter"]
      delegate: Rectangle {
        id: key
        required property string modelData
        readonly property bool isEnter: modelData === "enter"
        readonly property bool ready: isEnter ? root.account.complete
            : modelData === "erase" ? root.account.typed !== "" : !root.account.busy
        objectName: "pinKey" + modelData
        width: 76; height: 54; radius: 14
        color: press.pressed ? Shell.PanelStyle.drawerHover
            : isEnter && ready ? Shell.PanelStyle.accent : modelData === "erase" || isEnter ? "transparent" : Shell.PanelStyle.controlFill
        opacity: ready ? 1 : 0.4
        activeFocusOnTab: true
        function tap() {
          if (isEnter) root.account.enter();
          else if (modelData === "erase") root.account.erase();
          else root.account.type(modelData);
        }
        Accessible.role: Accessible.Button
        Accessible.name: ({erase: "Delete", enter: "Continue"})[modelData] ?? modelData
        Accessible.onPressAction: tap()
        Text {
          anchors.centerIn: parent
          visible: !glyph.visible
          text: key.modelData
          color: Shell.Theme.colors.text
          font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: 22
        }
        Image {
          id: glyph
          anchors.centerIn: parent
          visible: key.isEnter || key.modelData === "erase"
          width: 22; height: 22; sourceSize: Qt.size(66, 66)
          source: !visible ? "" : Qt.resolvedUrl("icons/" + (key.isEnter ? key.ready ? "next-dark" : "next" : "erase") + ".svg")
        }
        MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: key.tap() }
      }
    }
  }
}
