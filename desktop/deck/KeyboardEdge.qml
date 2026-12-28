import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

// The space above Wheekboard. Its height tells how much Wheekboard takes, and it has
// a button to put Wheekboard away, which has none itself.
PanelWindow {
  id: root
  visible: Deck.Keyboard.running
  color: "transparent"
  anchors { top: true; bottom: true; right: true }
  implicitWidth: 56
  WlrLayershell.layer: WlrLayer.Top
  WlrLayershell.namespace: "pond-keyboard-edge"
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Normal
  exclusiveZone: 0
  mask: Region { item: Deck.Keyboard.shown ? button : null }

  Binding {
    target: Deck.Keyboard
    property: "height"
    // Only while Wheekboard may show, as this has another height until it is on the screen.
    value: {
      const taken = Deck.Keyboard.wanted && root.screen ? root.screen.height - root.height : 0;
      return taken > 40 ? taken : 0;
    }
  }

  Rectangle {
    id: button
    visible: Deck.Keyboard.shown
    anchors { right: parent.right; bottom: parent.bottom; rightMargin: 8; bottomMargin: 8 }
    width: 40
    height: 40
    radius: 20
    color: Shell.Theme.colors.modalSurface
    Accessible.role: Accessible.Button
    Accessible.name: "Put the keyboard away"
    Image {
      anchors.centerIn: parent
      width: 20
      height: 20
      source: Qt.resolvedUrl("icons/keyboard-away.svg")
      sourceSize: Qt.size(60, 60)
    }
    TapHandler { onTapped: Deck.Keyboard.putAway() }
  }
}
