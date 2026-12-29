pragma ComponentBehavior: Bound
import QtQuick
import "." as Deck
import ".." as Shell

// The digits, for when there is no bottom screen that could have them.
Grid {
  id: root
  required property Item ribbon
  readonly property var account: Deck.Account
  columns: 3
  spacing: 8
  Repeater {
    model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "erase"]
    delegate: Item {
      id: key
      required property string modelData
      readonly property bool isErase: modelData === "erase"
      readonly property real radius: 12
      objectName: "pinKey" + modelData
      width: 76; height: 46
      enabled: modelData !== ""
      activeFocusOnTab: enabled
      function tap() {
        if (isErase) root.account.erase();
        else root.account.type(modelData);
      }
      Accessible.role: Accessible.Button
      Accessible.name: isErase ? "Delete" : modelData
      Accessible.onPressAction: tap()
      Deck.Glass {
        anchors.fill: parent
        ribbon: root.ribbon
        radius: key.radius
        lift: press.pressed ? 0.12 : 0
        visible: key.enabled && !key.isErase
      }
      Text {
        anchors.centerIn: parent
        text: key.isErase ? "" : key.modelData
        color: "white"
        font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: 21
      }
      Image {
        anchors.centerIn: parent
        visible: key.isErase
        opacity: press.pressed ? 0.6 : 1
        width: 22; height: 22; sourceSize: Qt.size(66, 66)
        source: key.isErase ? Qt.resolvedUrl("icons/erase.svg") : ""
      }
      MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: key.tap() }
    }
  }
}
