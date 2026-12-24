import QtQuick
import Quickshell
import Quickshell.Wayland

// Shows where the edge swipe starts. niri handles the swipe itself.
PanelWindow {
  color: "transparent"
  anchors.bottom: true
  implicitWidth: 120
  implicitHeight: 10
  WlrLayershell.layer: WlrLayer.Top
  WlrLayershell.namespace: "pond-pill"
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  mask: Region {}

  Rectangle {
    anchors.centerIn: parent
    width: 110
    height: 4
    radius: 2
    color: "white"
    opacity: 0.7
    border.width: 0
  }
}
