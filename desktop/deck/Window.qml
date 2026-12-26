pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

Scope {
  id: root
  required property var screen

  PanelWindow {
    id: window
    screen: root.screen
    visible: Deck.State.shown
    color: "transparent"
    anchors { left: true; right: true; top: true; bottom: true }
    // Apps that use both screens cover the top layer.
    WlrLayershell.layer: Deck.State.guest && Deck.State.raised ? WlrLayer.Overlay : WlrLayer.Top
    WlrLayershell.namespace: "pond-deck"
    // Taps here must leave the keyboard with the window on the other screen.
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    WlrLayershell.exclusionMode: ExclusionMode.Normal
    exclusiveZone: 0
    BackgroundEffect.blurRegion: Shell.Theme.translucent && !Deck.State.hasOwnScreen ? center.blurRegion : null

    Deck.Pad {
      id: pad
      anchors.fill: parent
      visible: window.visible && Deck.State.hasOwnScreen && !Deck.State.covered
      panes: Deck.State.view === "apps" ? [letters]
          : center.visible ? center.plates.map(at => Qt.rect(center.x + at.x, center.y + at.y, at.width, at.height)) : []
    }

    // In place of the letters.
    Deck.Apps {
      x: pad.letters.x
      y: pad.letters.y
      width: pad.letters.width
      height: pad.letters.height
      visible: Deck.State.view === "apps"
    }
    Deck.Center {
      id: center
      x: pad.letters.x
      y: pad.letters.y + pad.letters.height - height
      width: pad.letters.width
      visible: Deck.State.view === "center"
    }
    // In place of the trackpad.
    Deck.Finder {
      x: pad.trackpad.x
      y: pad.trackpad.y
      width: pad.trackpad.width
      height: pad.trackpad.height
      visible: Deck.State.view === "find"
    }
  }

  // Over an app that has this screen: swiping up from here brings the keyboard,
  // and swiping up again puts it away. Opens after the keyboard, and so above it.
  PanelWindow {
    screen: root.screen
    visible: Deck.State.guest !== 0
    color: "transparent"
    anchors { left: true; right: true; bottom: true }
    implicitHeight: 14
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "pond-deck-edge"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    WlrLayershell.exclusionMode: ExclusionMode.Ignore

    MultiPointTouchArea {
      anchors.fill: parent
      maximumTouchPoints: 1
      property bool done: false
      onPressed: done = false
      onUpdated: points => {
        if (done || points[0].startY - points[0].y < 40) return;
        done = true;
        Deck.State.raise(!Deck.State.raised);
      }
    }
    Rectangle {
      anchors.horizontalCenter: parent.horizontalCenter
      y: 7
      width: 110
      height: 4
      radius: 2
      color: "white"
      opacity: 0.5
    }
  }
}
