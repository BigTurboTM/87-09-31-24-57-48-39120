import QtQuick
import ".." as Shell

// Around what the controller's buttons act on.
Rectangle {
  anchors.fill: parent
  z: 10
  radius: parent?.radius ?? 10
  color: "transparent"
  border.width: 2
  border.color: Shell.PanelStyle.accent
}
