pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Thor.Input
import "." as Deck
import ".." as Shell

// The keyboard and trackpad for the top screen, with what it shows reflected
// between the keys. The apps can take the place of the letters.
Item {
  id: root
  readonly property alias letters: pad.letters
  readonly property var topScreen: Quickshell.screens.find(screen => screen.name === Deck.State.targetName) ?? null

  // Under the ground, which covers it.
  Item {
    id: top
    width: 480
    height: 270
    layer.enabled: true
    layer.mipmap: true
    layer.smooth: true
    ScreencopyView {
      id: view
      anchors.fill: parent
      captureSource: Deck.State.hasOwnScreen && root.visible ? root.topScreen : null
    }
  }

  PadView {
    id: pad
    anchors.fill: parent
    output: VirtualInput
    topScale: root.topScreen?.devicePixelRatio ?? 1
    words: Quickshell.shellPath("deck/words-en.txt")
    readsText: Deck.State.hasOwnScreen
    lettersHidden: Deck.State.appsOpen
    litKey: Deck.State.appsOpen ? "Apps" : ""
    fontFamily: Shell.Theme.fontFamily
    picture: view.hasContent ? top : null
    // Comes once something has changed there.
    onLooked: if (view.hasContent) view.captureFrame()
    onAction: name => {
      if (name === "Apps") Deck.State.toggle();
      else if (name === "Overview") Quickshell.execDetached(["niri", "msg", "action", "toggle-overview"]);
      else if (name === "Resize") Deck.State.act("switch-preset-window-width");
      else if (name === "Close") Deck.State.act("close-window");
    }
  }

  Binding {
    target: VirtualInput
    property: "screen"
    value: Deck.State.targetName
  }
  Connections {
    target: Deck.State
    // Another window has another text.
    function onTargetWindowChanged() { pad.forgetText(); }
  }
}
