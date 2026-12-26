pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Widgets
import "." as Deck
import ".." as Shell

// What the letters typed, and the apps that fit, in place of the trackpad.
Item {
  id: root

  // The trackpad below gets no touches.
  MouseArea { anchors.fill: parent }

  Image {
    id: glass
    x: 14
    y: 14
    width: 18
    height: 18
    source: Shell.Theme.icon("search.svg")
    sourceSize: Qt.size(54, 54)
    opacity: 0.8
  }
  Text {
    id: typed
    x: 42
    anchors.verticalCenter: glass.verticalCenter
    width: Math.min(implicitWidth, root.width - x - 16)
    text: Deck.State.query
    textFormat: Text.PlainText
    elide: Text.ElideLeft
    color: "white"
    font.family: Shell.Theme.fontFamily
    font.pixelSize: 18
  }
  Rectangle {
    x: typed.x + typed.width + 1
    anchors.verticalCenter: glass.verticalCenter
    width: 2
    height: 20
    color: "white"
  }
  Text {
    x: typed.x + 8
    anchors.verticalCenter: glass.verticalCenter
    visible: !Deck.State.query
    text: "Type an app's name"
    color: Qt.rgba(1, 1, 1, 0.6)
    font.family: Shell.Theme.fontFamily
    font.pixelSize: 15
  }

  ListView {
    id: hits
    x: 8
    y: root.height - height - 8
    width: root.width - 16
    height: 38
    clip: true
    orientation: ListView.Horizontal
    spacing: 6
    model: ScriptModel { values: Deck.State.found.slice(0, 8) }
    onCountChanged: positionViewAtBeginning()
    Connections {
      target: Deck.State
      function onHitChanged() { hits.positionViewAtIndex(Deck.State.hit, ListView.Contain); }
    }
    delegate: Rectangle {
      id: hit
      required property var modelData
      required property int index
      // Enter opens this one: the first, unless the controller chose another.
      readonly property bool first: index === Deck.State.hit
      width: name.x + name.implicitWidth + 14
      height: hits.height
      radius: height / 2
      color: first ? "white" : press.pressed ? Qt.rgba(1, 1, 1, 0.3) : Qt.rgba(1, 1, 1, 0.14)
      Accessible.role: Accessible.Button
      Accessible.name: modelData.name
      Accessible.onPressAction: Deck.State.launch(modelData)
      IconImage {
        x: 9
        anchors.verticalCenter: parent.verticalCenter
        implicitSize: 22
        source: Quickshell.iconPath(hit.modelData.icon, "application-x-executable")
      }
      Text {
        id: name
        x: 38
        anchors.verticalCenter: parent.verticalCenter
        text: hit.modelData.name
        textFormat: Text.PlainText
        color: hit.first ? "#1D1D1F" : "white"
        font.family: Shell.Theme.fontFamily
        font.weight: Font.Medium
        font.pixelSize: 14
      }
      MouseArea {
        id: press
        anchors.fill: parent
        onClicked: Deck.State.launch(hit.modelData)
      }
    }
  }
  Text {
    x: 16
    anchors.verticalCenter: hits.verticalCenter
    visible: !hits.count
    text: "No app with that name"
    color: Qt.rgba(1, 1, 1, 0.6)
    font.family: Shell.Theme.fontFamily
    font.pixelSize: 14
  }
}
