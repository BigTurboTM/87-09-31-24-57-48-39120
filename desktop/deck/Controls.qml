pragma ComponentBehavior: Bound
import QtQuick
import "." as Deck
import ".." as Shell

Deck.Plate {
  id: root
  height: 48
  // With outputVolume, outputMuted and setOutputVolume().
  required property var audio
  // "Volume" or "Brightness", if the controller is there.
  property string current: ""
  function change(by) {
    if (current === "Volume") root.audio.setOutputVolume(Math.max(0, Math.min(1, root.audio.outputVolume + by)));
    // Not all the way down, where nothing can be seen.
    else Deck.Brightness.set(Math.max(0.05, Math.min(1, Deck.Brightness.value + by)));
  }

  Row {
    x: 14
    y: 4
    spacing: 18
    Repeater {
      model: [
        {icon: "../assets/sound.svg", name: "Volume"},
        {icon: "../assets/brightness.svg", name: "Brightness"}
      ]
      Item {
        id: level
        required property var modelData
        required property int index
        readonly property bool volume: index === 0
        width: (root.width - 28 - 18) / 2
        height: 40

        Deck.Ring {
          anchors.leftMargin: -8
          anchors.rightMargin: -8
          visible: root.current === level.modelData.name
        }
        Image {
          anchors.verticalCenter: parent.verticalCenter
          width: 18
          height: 18
          source: level.modelData.icon
          sourceSize: Qt.size(36, 36)
          fillMode: Image.PreserveAspectFit
          opacity: 0.8
        }
        Shell.Slider {
          id: slider
          // Leaves room for the handle at both ends.
          readonly property int overhang: 17
          x: 22 + overhang
          // Pond's slider is drawn for a mouse.
          scale: 1.25
          transformOrigin: Item.TopLeft
          width: (level.width - x - overhang) / scale
          height: 32
          externalValue: level.volume ? root.audio.outputVolume : Deck.Brightness.value
          muted: level.volume && root.audio.outputMuted
          Accessible.name: level.modelData.name
          onMoved: {
            if (level.volume) root.audio.setOutputVolume(value);
            else Deck.Brightness.set(value);
          }
        }
      }
    }
  }
}
