//@ pragma Env QSG_RENDER_LOOP = threaded
//@ pragma AppId thor-game-mode
//@ pragma ShellId thor-game-mode
import QtQuick
import Quickshell
import Thor.Input
import "deck" as Deck

// The bottom screen in Game Mode: the keyboard and trackpad, and the action center
// that the AYN button opens there too. /usr/libexec/thor/bottom-keyboard starts it.
//
// Nothing here may use Deck.State or niri's messages, which are the desktop's.
ShellRoot {
  id: root
  property bool centerOpen: false
  // Without a window, gamescope turns the screen off.
  property bool bottomOn: true

  // Right after logging in, we may not be allowed to add a keyboard yet. systemd tries again.
  Component.onCompleted: if (!KernelInput.available) Qt.exit(1)

  SystemKey {
    keyboard: "InputPlumber Keyboard"
    // What the AYN button is: see build/customize.sh.
    code: 184
    onPressed: {
      root.centerOpen = !root.bottomOn || !root.centerOpen;
      root.bottomOn = true;
    }
  }

  GameWindow {
    id: gameWindow
    window: content.Window.window
    screen: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
    inFront: root.centerOpen
  }

  FloatingWindow {
    id: window
    visible: root.bottomOn
    title: "Keyboard"
    color: "black"
    fullscreen: true
    // gamescope makes it this large too, but a little later.
    implicitWidth: screen?.width ?? 1240
    implicitHeight: screen?.height ?? 1080

    Item {
      id: content
      anchors.fill: parent

      PadView {
        id: pad
        anchors.fill: parent
        output: KernelInput
        // Nothing to open or close: the Thor has buttons for Steam's menus.
        hasActions: false
        words: Quickshell.shellPath("deck/words-en.txt")
        lettersHidden: root.centerOpen
        paneRadius: Look.panelRadius * center.scale
        panes: center.visible ? center.plates.map(at => Qt.rect(center.x + at.x * center.scale, center.y + at.y * center.scale,
            at.width * center.scale, at.height * center.scale)) : []
      }

      Deck.GameCenter {
        id: center
        // As large as in the desktop, where this screen is 496 wide.
        scale: content.width / 496
        transformOrigin: Item.TopLeft
        x: pad.letters.x
        y: pad.letters.y + pad.letters.height - height * scale
        width: pad.letters.width / scale
        visible: root.centerOpen
        place: gameWindow
        topScreen: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
        onBottomOff: {
          root.centerOpen = false;
          root.bottomOn = false;
        }
      }
    }
  }
}
