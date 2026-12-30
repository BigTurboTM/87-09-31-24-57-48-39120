import QtQuick
import ".." as Shell

// Around what the controller's buttons act on.
Rectangle {
  anchors.fill: parent
  z: 10
  radius: parent?.radius ?? Shell.Look.rowRadius
  color: "transparent"
  border.width: Shell.Look.focusWidth
  border.color: Shell.Look.main
}
