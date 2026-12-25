import QtQuick
import Quickshell

// An app with something for each screen. With FULL, it asks for both screens
// itself, and otherwise opens two normal windows.
ShellRoot {
  readonly property bool full: !!Quickshell.env("FULL")
  function find(name) { return Quickshell.screens.find(screen => screen.name === Quickshell.env(name)); }

  FloatingWindow {
    screen: find("TEST_TOP")
    fullscreen: full
    title: "First"
    color: "darkgreen"
  }
  Timer {
    id: later
    interval: 1000
    running: true
  }
  LazyLoader {
    active: !later.running
    FloatingWindow {
      screen: find(full ? "TEST_BOTTOM" : "TEST_TOP")
      fullscreen: full
      title: "Second"
      color: "darkorange"
    }
  }
}
