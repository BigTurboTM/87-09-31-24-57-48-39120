pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Thor.Input
import "." as Deck
import ".." as Shell

// The keyboard and trackpad for the top screen, with what it shows reflected
// between the keys, and a strip for the windows above. While looking for an app, the
// letters type its name instead.
Item {
  id: root
  readonly property alias letters: pad.letters
  readonly property alias trackpad: pad.trackpad
  // The glass below what is in place of the letters.
  property alias panes: pad.panes
  readonly property bool finding: Deck.State.view === "find"
  readonly property var topScreen: Quickshell.screens.find(screen => screen.name === Deck.State.primary)
      ?? Quickshell.screens.find(screen => screen.name === Deck.State.targetName) ?? null

  ScreencopyView {
    id: view
    width: 480
    height: 270
    captureSource: Deck.State.hasOwnScreen && root.visible ? root.topScreen : null
  }
  FramePace {
    // 30 a second look like a mirror and cost half as much as 60. Fast typing comes first.
    interval: pad.typing ? 100 : 33
    // The picture comes once something has changed there.
    onDue: if (view.hasContent) view.captureFrame()
  }

  PadView {
    id: pad
    anchors.fill: parent
    output: root.finding ? reader : VirtualInput
    corrects: !root.finding && !digits
    topScale: root.topScreen?.devicePixelRatio ?? 1
    words: Quickshell.shellPath("deck/words-en.txt")
    readsText: Deck.State.hasOwnScreen
    hasStrip: true
    onStripTapped: x => strip.tap(x)
    onStripSlid: way => strip.slide(way)
    onStripLeft: speed => strip.letGo(speed)
    digits: Deck.Account.takesPin || Deck.Ask.takesPin
    lettersHidden: Deck.State.view !== "" && !root.finding
    paneRadius: Shell.Theme.sidebarCardRadius
    litKey: Deck.State.appsOpen ? "Apps" : ""
    fontFamily: Shell.Theme.fontFamily
    picture: view.hasContent ? view : null
    onTextFieldEntered: Deck.State.textFieldUsed()
    onAction: name => {
      if (name === "Apps") Deck.State.toggleApps();
      else if (name === "Close") Deck.State.act("close-window");
    }
  }

  Deck.Strip {
    id: strip
    width: pad.strip.width
    height: pad.strip.height
    visible: height > 0
    linesShown: !pad.suggesting
  }

  KeyReader {
    id: reader
    onTyped: text => Deck.State.query = (Deck.State.query + text).replace(/^ +/, "")
    onErased: {
      if (Deck.State.query) Deck.State.query = Deck.State.query.slice(0, -1);
      else Deck.State.show("apps");
    }
    onEntered: if (Deck.State.found.length) Deck.State.launch(Deck.State.found[Deck.State.hit])
    onLeft: Deck.State.close()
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
