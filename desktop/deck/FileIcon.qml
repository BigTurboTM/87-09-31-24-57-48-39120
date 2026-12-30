import QtQuick
import QtQuick.Effects

// A small picture of a file, or the sign of what it is.
Item {
  id: root
  property string kind: "file"
  property string thumbnail: ""
  property real radius: 4
  // Room for a name under the sign.
  property real below: 0
  readonly property bool drawn: picture.status === Image.Ready
  readonly property string sign: ({folder: "folder", picture: "pictures", video: "videos", sound: "sound"})[kind] ?? "documents"

  Image {
    anchors.centerIn: parent
    anchors.verticalCenterOffset: -root.below / 2
    visible: !root.drawn
    width: 22
    height: 22
    source: Qt.resolvedUrl(`icons/files/${root.sign}.svg`)
    sourceSize: Qt.size(66, 66)
  }
  Image {
    id: picture
    anchors.fill: parent
    visible: false
    // A picture from a phone takes a while.
    asynchronous: true
    autoTransform: true
    fillMode: Image.PreserveAspectCrop
    // Not at its full size, before this has one.
    source: width > 0 ? root.thumbnail : ""
    // The screen has more than two pixels for each unit.
    sourceSize: Qt.size(width * 2.25, height * 2.25)
    layer.enabled: true
  }
  MultiEffect {
    anchors.fill: parent
    visible: root.drawn
    source: picture
    maskEnabled: true
    maskThresholdMin: 0.5
    maskSpreadAtMin: 1
    maskSource: mask
  }
  Rectangle {
    id: mask
    anchors.fill: parent
    visible: false
    layer.enabled: true
    radius: root.radius
    antialiasing: true
  }
}
