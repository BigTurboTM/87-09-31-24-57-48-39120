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
  // The overview shrinks the bottom layer. Without windows here there is
  // nothing to show in it, so the buttons stay where they are.
  readonly property bool keepsPlace: Shell.NiriMsg.overviewOpen
      && !Deck.State.covered

  visible: Deck.State.hasOwnScreen || Deck.State.raised
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: Deck.State.raised || Deck.State.padShown || keepsPlace ? WlrLayer.Top : WlrLayer.Bottom
  WlrLayershell.namespace: "pond-deck"
  // Taps here must leave the keyboard with the window on the other screen.
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Normal
  exclusiveZone: 0
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? cardBlur : null
  Region {
    id: cardBlur
    regions: pad.visible ? [] : apps.visible ? [apps.blurRegion, controls.blurRegion] : [controls.blurRegion]
  }

  Deck.Apps {
    id: apps
    visible: height >= 100 && !pad.visible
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
    visible: !pad.visible
  }

  Deck.Pad {
    id: pad
    anchors.fill: parent
    visible: Deck.State.padShown
  }
}
