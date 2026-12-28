pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell
import "../settings" as Settings
import "../settings/appearance" as Appearance
import "../audio" as Audio

// The action center that the AYN button opens.
Item {
  id: root
  height: content.height
  // Where the controller is.
  property int at: 0
  onVisibleChanged: {
    at = 0;
    if (visible) Deck.Brightness.refresh();
  }
  readonly property var spots: ["Volume", "Brightness"].concat(share.visible ? ["Share"] : [], tiles.visible ? [topTile, bottomTile, gameTile] : [])
  readonly property var spot: Deck.State.guided ? spots[Math.min(at, spots.length - 1)] : null

  Connections {
    target: Deck.State
    enabled: root.visible
    function onPressed(code) {
      const tile = root.spot as Deck.Tile;
      const by = {[Deck.State.keyUp]: -1, [Deck.State.keyDown]: 1, [Deck.State.keyLeft]: -1, [Deck.State.keyRight]: 1}[code];
      const sideways = code === Deck.State.keyLeft || code === Deck.State.keyRight;
      const first = root.spots.indexOf(topTile);
      if (code === Deck.State.keyEnter) {
        if (tile) { if (!tile.stuck) tile.picked(); }
        else if (root.spot === "Share") Deck.State.choose(!Deck.State.choiceOn);
        else if (root.spot === "Volume") Audio.State.toggleOutputMute();
      } else if (by && tile) {
        // The tiles are beside each other, and the rest is above them.
        if (sideways) root.at = Math.max(first, Math.min(root.spots.length - 1, root.at + by));
        else if (by < 0) root.at = first - 1;
      } else if (by && !sideways) {
        root.at = Math.max(0, Math.min(root.spots.length - 1, root.at + by));
      } else if (by && root.spot !== "Share") {
        controls.change(by * 0.05);
      }
    }
  }
  Connections {
    target: Appearance.State
    function onKeyboardBrightnessChanged(outputName, value) {
      if (outputName === Deck.Brightness.primary) Deck.Brightness.value = value;
    }
  }
  // What shows of it without the bottom screen.
  readonly property Region blurRegion: Region {
    regions: [controls.blurRegion, share.visible ? share.blurRegion : null]
  }

  // Where its plates are.
  readonly property var plates: [controls, share, ...tiles.children].filter(plate => plate.visible && plate.width > 0)
      .map(plate => {
        const inTiles = plate.parent === tiles;
        return Qt.rect(plate.x + (inTiles ? tiles.x : 0), plate.y + (inTiles ? tiles.y : 0), plate.width, plate.height);
      })

  Column {
    id: content
    width: parent.width
    spacing: 8

    Deck.Controls {
      id: controls
      width: parent.width
      audio: Audio.State
      current: typeof root.spot === "string" ? root.spot : ""
    }
    Deck.Share {
      id: share
      width: parent.width
      visible: Deck.State.choice !== ""
      current: root.spot === "Share"
    }
    Row {
      id: tiles
      width: parent.width
      spacing: 8
      visible: Deck.State.twoScreens
      readonly property real part: (width - 2 * spacing) / 3

      Deck.Tile {
        id: topTile
        width: tiles.part
        current: root.spot === topTile
        label: "Top screen"
        note: on && stuck ? "The only one on" : ""
        icon: Qt.resolvedUrl("icons/top-screen.svg")
        on: Deck.State.topOn
        stuck: on && !Deck.State.bottomOn
        onPicked: Deck.State.setScreen("top", !on)
      }
      Deck.Tile {
        id: bottomTile
        width: tiles.part
        current: root.spot === bottomTile
        label: "Bottom screen"
        note: on && stuck ? "The only one on" : ""
        icon: Qt.resolvedUrl("icons/bottom-screen.svg")
        on: Deck.State.bottomOn
        stuck: on && !Deck.State.topOn
        onPicked: Deck.State.setScreen("bottom", !on)
      }
      Deck.Tile {
        id: gameTile
        width: tiles.part
        current: root.spot === gameTile
        label: "Game Mode"
        note: "Closes your apps"
        icon: Qt.resolvedUrl("icons/gamepad.svg")
        isSwitch: false
        onPicked: {
          Deck.State.close();
          Settings.State.requestSessionAction("gamemode");
        }
      }
    }
  }
}
