import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

PanelWindow {
  id: root
  readonly property int margin: Shell.Theme.sidebarOuterMargin
  // The lowest strip belongs to the edge swipe.
  readonly property int edge: 20

  visible: Deck.State.hasOwnScreen || Deck.State.raised
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: Deck.State.raised ? WlrLayer.Top : WlrLayer.Bottom
  WlrLayershell.namespace: "pond-deck"
  // Taps here must leave the keyboard with the window on the other screen.
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  // Shrinks to make room when the on-screen keyboard opens.
  WlrLayershell.exclusionMode: ExclusionMode.Normal
  exclusiveZone: 0
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? cardBlur : null
  Region {
    id: cardBlur
    regions: apps.visible ? [apps.blurRegion, controls.blurRegion] : [controls.blurRegion]
  }

  Deck.Apps {
    id: apps
    visible: height >= 100
    x: root.margin
    y: root.margin
    width: root.width - root.margin * 2
    height: controls.y - y - Shell.Theme.sidebarCardGap
  }

  Deck.Controls {
    id: controls
    x: root.margin
    y: root.height - height - root.edge
    width: root.width - root.margin * 2
  }
}
