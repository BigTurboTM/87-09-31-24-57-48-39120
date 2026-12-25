import QtQuick
import Quickshell

// An app with something for each screen. With FULL, it asks for both screens
// itself, and otherwise opens two normal windows on the top one.
ShellRoot {
  readonly property bool full: !!Quickshell.env("FULL")

  component Half: Window {
    required property string output
    readonly property var target: Qt.application.screens.find(screen => screen.name === Quickshell.env(output))
    // Qt goes by the position.
    x: target.virtualX
    y: target.virtualY
    width: full ? target.width : 400
    height: full ? target.height : 300
    visibility: full ? Window.FullScreen : Window.Windowed
  }

  Half {
    output: "TEST_TOP"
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
    Half {
      output: full ? "TEST_BOTTOM" : "TEST_TOP"
      title: "Second"
      color: "darkorange"
    }
  }
}
