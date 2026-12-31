import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pipewire
import Thor.Input
import "." as Deck
import ".." as Shell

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
  // Whether to leave a running game, in place of the levels and tiles.
  property bool asking: false
  function leave() { Quickshell.execDetached(["steamos-session-select", "desktop"]); }
  onAskingChanged: if (asking) settling.restart()
  // A second tap on the tile must not answer.
  Timer { id: settling; interval: 400 }
  Process {
    id: games
    // Steam starts every game through this, those that aren't from Steam too.
    command: ["pgrep", "-f", "SteamLaunch AppId="]
    // 1 is none. If it can't tell, ask.
    onExited: code => { if (code === 1) root.leave(); else root.asking = root.visible; }
  }

  onVisibleChanged: {
    asking = false;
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
  readonly property var plates: asking ? [Qt.rect(0, 0, width, height)] : [controls, ...tiles.children].filter(plate => plate.width > 0)
      .map(plate => plate.parent === tiles ? Qt.rect(tiles.x + plate.x, tiles.y + plate.y, plate.width, plate.height)
          : Qt.rect(plate.x, plate.y, plate.width, plate.height))

  Deck.Plate {
    objectName: "gameQuestion"
    visible: root.asking
    anchors.fill: parent
    Accessible.role: Accessible.Dialog
    Accessible.name: title.text
    Text {
      id: title
      x: 20; y: 16
      text: "Switch to Desktop Mode?"
      color: Shell.Theme.colors.text
      font.family: Shell.Theme.titleFontFamily; font.weight: Shell.Look.titleWeight; font.pixelSize: Shell.Look.titleSize
    }
    Text {
      x: 20; y: title.y + title.height + 4
      text: "This closes your game."
      color: Shell.Theme.colors.secondText
      font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.textSize
    }
    Row {
      x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 14
      spacing: 8
      readonly property real part: (parent.width - 2 * x - spacing) / 2
      Shell.ActionButton {
        width: parent.part
        text: "Cancel"
        onClicked: if (!settling.running) root.asking = false
      }
      Shell.ActionButton {
        width: parent.part
        main: true
        text: "Switch"
        onClicked: if (!settling.running) { root.asking = false; root.leave(); }
      }
    }
  }

  Column {
    id: content
    // Keeps its height.
    opacity: root.asking ? 0 : 1
    enabled: !root.asking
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
        onPicked: games.running = true
      }
    }
  }
}
