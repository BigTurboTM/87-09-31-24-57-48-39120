pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell
import "../settings" as Settings

// The action center that the AYN button opens.
Item {
  id: root
  height: content.height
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

    Deck.Controls { id: controls; width: parent.width }
    Deck.Share {
      id: share
      width: parent.width
      visible: Deck.State.choice !== ""
    }
    Row {
      id: tiles
      width: parent.width
      spacing: 8
      visible: Deck.State.twoScreens
      readonly property real part: (width - 2 * spacing) / 3

      Deck.Tile {
        width: tiles.part
        label: "Top screen"
        note: on && stuck ? "The only one on" : ""
        icon: Qt.resolvedUrl("icons/top-screen.svg")
        on: Deck.State.topOn
        stuck: on && !Deck.State.bottomOn
        onPicked: Deck.State.setScreen("top", !on)
      }
      Deck.Tile {
        width: tiles.part
        label: "Bottom screen"
        note: on && stuck ? "The only one on" : ""
        icon: Qt.resolvedUrl("icons/bottom-screen.svg")
        on: Deck.State.bottomOn
        stuck: on && !Deck.State.topOn
        onPicked: Deck.State.setScreen("bottom", !on)
      }
      Deck.Tile {
        width: tiles.part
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
