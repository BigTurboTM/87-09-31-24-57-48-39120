import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

PanelWindow {
  id: root

  visible: Deck.State.shown
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Top
  WlrLayershell.namespace: "pond-deck"
  // Taps here must leave the keyboard with the window on the other screen.
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Normal
  exclusiveZone: 0
  BackgroundEffect.blurRegion: Shell.Theme.translucent && apps.visible ? cardBlur : null
  Region {
    id: cardBlur
    regions: [apps.blurRegion, controls.blurRegion]
  }

  Deck.Pad {
    id: pad
    anchors.fill: parent
    visible: root.visible
  }

  // In place of the letters.
  Item {
    x: pad.letters.x
    y: pad.letters.y
    width: pad.letters.width
    height: pad.letters.height
    visible: Deck.State.appsOpen

    Deck.Apps {
      id: apps
      width: parent.width
      height: controls.y - Shell.Theme.sidebarCardGap
    }
    Deck.Controls {
      id: controls
      y: parent.height - height
      width: parent.width
    }
  }
}
