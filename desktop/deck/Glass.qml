import QtQuick

// A pane of liquid glass on a Ribbon.
ShaderEffect {
  id: root
  required property Item ribbon
  property real radius: 14
  property real lift: 0
  readonly property real time: ribbon.time
  readonly property real high: ribbon.high
  readonly property size size: Qt.size(width, height)
  // Asked for again with every picture, as the pane moves with what it is in.
  readonly property point origin: { ribbon.time; return mapToItem(ribbon, 0, 0); }
  mesh: GridMesh { resolution: Qt.size(32, 1) }
  vertexShader: "qrc:/thor/input/ribbon.vert.qsb"
  fragmentShader: "qrc:/thor/input/pane.frag.qsb"
}
