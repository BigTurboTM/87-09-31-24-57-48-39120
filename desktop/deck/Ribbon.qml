import QtQuick
import Thor.Input

// The moving background of the first setup. Its glass is Glass, as niri draws none on a
// window's own picture.
ShaderEffect {
  id: root
  // It starts where it looks best.
  property real time: 37
  readonly property real high: height
  readonly property point origin: Qt.point(0, 0)
  readonly property size size: Qt.size(width, height)
  readonly property real radius: 0
  readonly property real lift: 0
  blending: opacity < 1
  mesh: GridMesh { resolution: Qt.size(128, 1) }
  vertexShader: "qrc:/thor/input/ribbon.vert.qsb"
  fragmentShader: "qrc:/thor/input/ribbon.frag.qsb"

  // It is slow, so 30 pictures a second look the same as 60.
  FramePace {
    interval: 33
    onDue: root.time += 0.033
  }
}
