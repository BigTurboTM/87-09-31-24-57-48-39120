import QtQuick
import "." as Deck
import ".." as Shell

// A file or folder, as a row, or among pictures as a tile. Also something to choose
// that has no picture at all.
Rectangle {
  id: root
  property string label: ""
  property string kind: ""
  property string thumbnail: ""
  property string note: ""
  property bool tile: false
  property bool picked: false
  // The arrow keys and the controller are here.
  property bool current: false
  signal tapped

  readonly property bool shows: tile && icon.drawn
  implicitHeight: Shell.Look.rowHeight
  radius: Shell.Look.rowRadius
  color: shows ? "transparent" : current || press.pressed ? Shell.Look.high
      : picked || press.containsMouse ? Shell.Look.chosen : Shell.Look.low
  Accessible.role: kind ? Accessible.ListItem : Accessible.RadioButton
  Accessible.name: label
  Accessible.checked: picked
  Accessible.onPressAction: tapped()

  Deck.FileIcon {
    id: icon
    visible: root.kind !== ""
    x: root.tile ? 0 : 12
    y: root.tile ? 0 : (root.height - height) / 2
    width: root.tile ? root.width : 22
    height: root.tile ? root.height : 22
    below: root.tile ? 22 : 0
    radius: root.tile ? root.radius : 4
    kind: root.kind
    thumbnail: root.thumbnail
  }
  Text {
    visible: !root.shows
    x: root.tile ? 8 : root.kind ? 46 : 14
    y: root.tile ? root.height - height - 10 : (root.height - height) / 2
    width: root.tile ? root.width - 16 : (root.note ? note.x - 12 : tick.visible ? tick.x - 10 : root.width - 14) - x
    text: root.label
    textFormat: Text.PlainText
    horizontalAlignment: root.tile ? Text.AlignHCenter : Text.AlignLeft
    // The end of a name says what it is, and often which one.
    elide: Text.ElideMiddle
    color: Shell.Look.text
    font.family: Shell.Look.font
    font.pixelSize: root.tile ? Shell.Look.secondSize : Shell.Look.textSize
    font.weight: root.picked ? Shell.Look.chosenWeight : Shell.Look.textWeight
  }
  Text {
    id: note
    visible: !root.tile
    x: (tick.visible ? tick.x - 10 : root.width - 14) - width
    anchors.verticalCenter: parent.verticalCenter
    text: root.note
    color: Shell.Theme.colors.secondText
    font.family: Shell.Look.font
    font.pixelSize: Shell.Look.secondSize
  }
  // On a picture, a fill has to be above it.
  Rectangle {
    anchors.fill: parent
    visible: root.shows && (root.current || press.pressed)
    radius: root.radius
    color: Shell.Look.high
  }
  Rectangle {
    visible: root.shows && (root.picked || root.current)
    anchors.fill: parent
    anchors.margins: -4
    radius: root.radius + 4
    color: "transparent"
    border.width: Shell.Look.focusWidth
    border.color: Shell.Look.main
  }
  Rectangle {
    id: tick
    visible: root.picked
    x: root.width - width - (root.tile ? 6 : 12)
    y: root.tile ? root.height - height - 6 : (root.height - height) / 2
    width: 20
    height: 20
    radius: 10
    color: Shell.Look.main
    Image {
      anchors.centerIn: parent
      width: 13
      height: 13
      source: Qt.resolvedUrl("icons/files/tick.svg")
      sourceSize: Qt.size(39, 39)
    }
  }
  MouseArea {
    id: press
    anchors.fill: parent
    // Fingers leave no pointer behind.
    hoverEnabled: true
    onClicked: root.tapped()
  }
}
