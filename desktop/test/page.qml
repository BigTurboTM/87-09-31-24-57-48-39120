import QtQuick
import Quickshell
import Quickshell.Io

// Fills the top screen with a color. "paint" fades to another one and then keeps still.
ShellRoot {
  Window {
    id: page
    readonly property var target: Qt.application.screens.find(screen => screen.name === Quickshell.env("TEST_TOP"))
    property color to: "black"
    property int steps: 0
    x: target.virtualX
    y: target.virtualY
    width: target.width
    height: target.height
    visibility: Window.FullScreen
    title: "Page"
    color: Qt.darker(to, 1 + steps / 4)

    Timer {
      interval: 16
      repeat: true
      running: page.steps > 0
      onTriggered: page.steps--
    }
  }
  IpcHandler {
    target: "page"
    function paint(color: string): void {
      page.to = color;
      page.steps = 8;
    }
  }
}
