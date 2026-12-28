import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
import Thor.Input
import "." as Deck

// The action center in Game Mode. Center is the desktop's, and has the same levels
// and tiles, but works with niri.
Item {
  id: root
  height: content.height
  required property GameWindow place
  property string topScreen: ""
  signal bottomOff

  // Steam can turn it on and off too, so ask how it is.
  property bool topOn: true
  function look() { topOn = place.isLit(topScreen); }
  onVisibleChanged: {
    if (!visible) return;
    look();
    Deck.Brightness.refresh();
  }
  Timer {
    interval: 500
    repeat: true
    running: root.visible
    onTriggered: root.look()
  }

  QtObject {
    id: sound
    readonly property var level: Pipewire.ready ? Pipewire.defaultAudioSink?.audio ?? null : null
    readonly property real outputVolume: Math.max(0, Math.min(1, level?.volume ?? 0))
    readonly property bool outputMuted: level?.muted ?? false
    function setOutputVolume(value) {
      if (!level) return;
      level.muted = false;
      level.volume = value;
    }
  }
  PwObjectTracker { objects: [Pipewire.defaultAudioSink].filter(sink => sink) }

  // Where its plates are.
  readonly property var plates: [controls, ...tiles.children].filter(plate => plate.width > 0)
      .map(plate => plate.parent === tiles ? Qt.rect(tiles.x + plate.x, tiles.y + plate.y, plate.width, plate.height)
          : Qt.rect(plate.x, plate.y, plate.width, plate.height))

  Column {
    id: content
    width: parent.width
    spacing: 8

    Deck.Controls {
      id: controls
      width: parent.width
      audio: sound
    }
    Row {
      id: tiles
      width: parent.width
      spacing: 8
      readonly property real part: (width - 2 * spacing) / 3

      Deck.Tile {
        width: tiles.part
        label: "Top screen"
        icon: Qt.resolvedUrl("icons/top-screen.svg")
        on: root.topOn
        onPicked: Quickshell.execDetached(["/usr/libexec/thor/game-top-screen", on ? "off" : "on"])
      }
      Deck.Tile {
        width: tiles.part
        label: "Bottom screen"
        note: stuck ? "The only one on" : ""
        icon: Qt.resolvedUrl("icons/bottom-screen.svg")
        on: true
        stuck: !root.topOn
        onPicked: root.bottomOff()
      }
      Deck.Tile {
        width: tiles.part
        label: "Desktop Mode"
        note: "Closes your games"
        icon: Qt.resolvedUrl("icons/desktop.svg")
        isSwitch: false
        onPicked: Quickshell.execDetached(["steamos-session-select", "desktop"])
      }
    }
  }
}
