import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell

// Whether the app gets this screen for its second window.
Deck.Plate {
  id: root
  height: 44
  property bool current: false
  Deck.Ring { visible: root.current }
  readonly property string app: Deck.State.choice
  readonly property string name: (app && DesktopEntries.heuristicLookup(app)?.name) || app

  Text {
    x: 14
    width: toggle.x - x - 10
    anchors.verticalCenter: parent.verticalCenter
    text: `${root.name} can use this screen`
    textFormat: Text.PlainText
    elide: Text.ElideMiddle
    color: Shell.Theme.colors.text
    font.family: Shell.Theme.fontFamily
    font.pixelSize: Shell.Look.textSize
  }
  Shell.Toggle {
    id: toggle
    anchors.verticalCenter: parent.verticalCenter
    x: parent.width - width - 12
    checked: Deck.State.choiceOn
    Accessible.role: Accessible.CheckBox
    Accessible.name: `${root.name} can use this screen`
    onToggled: checked => Deck.State.choose(checked)
  }
}
