pragma ComponentBehavior: Bound
import QtQuick
// Has the shaders that Glass uses too.
import Thor.Input

// The login screen, for when signing in by itself didn't work. It looks like the first setup.
Rectangle {
  id: root
  color: "black"

  property string typed
  property bool wrong: false
  property bool busy: false
  // The bottom screen only has the ribbon.
  readonly property bool main: width > height * 1.5
  // The layout is for the top screen, 480 high.
  readonly property real unit: height / 480
  // A PIN has at least 4 digits.
  readonly property bool ready: typed.length >= 4 && !busy
  property int desktop: sessionModel.lastIndex

  function type(text) {
    if (busy) return;
    wrong = false;
    typed += text;
  }
  function erase() { if (!busy) typed = typed.slice(0, -1); }
  function signIn() {
    if (!ready) return;
    busy = true;
    sddm.login(userModel.lastUser || "armada", typed, desktop);
  }
  Connections {
    target: sddm
    function onLoginFailed() {
      root.typed = "";
      root.wrong = true;
      root.busy = false;
    }
  }
  Instantiator {
    model: sessionModel
    delegate: QtObject {
      required property int index
      required property string file
      Component.onCompleted: if (file.endsWith("thor-pond.desktop")) root.desktop = index
    }
  }

  ShaderEffect {
    id: ribbon
    // The same moment as in the startup picture. It stands still.
    readonly property real time: 37
    readonly property real high: height
    readonly property point origin: Qt.point(0, 0)
    readonly property size size: Qt.size(width, height)
    readonly property real radius: 0
    readonly property real lift: 0
    width: root.width / root.unit; height: 480
    scale: root.unit; transformOrigin: Item.TopLeft
    mesh: GridMesh { resolution: Qt.size(128, 1) }
    vertexShader: "qrc:/thor/input/ribbon.vert.qsb"
    fragmentShader: "qrc:/thor/input/ribbon.frag.qsb"

    Item {
      id: sheet
      anchors.fill: parent
      visible: root.main
      focus: true
      Keys.onPressed: event => {
        if (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete) root.erase();
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) root.signIn();
        // Also letters, as a password from before the setup can have them.
        else if (event.text > " ") root.type(event.text);
        else return;
        event.accepted = true;
      }

      Words {
        y: 40; height: 26
        text: "Enter your PIN"
        color: "white"
        font.weight: Font.DemiBold; font.pixelSize: 20; font.letterSpacing: -0.2
      }
      Words {
        y: 68; height: 20
        visible: root.wrong
        text: "Wrong PIN"
        color: "#E0E2E6"
        font.pixelSize: 15
      }
      Row {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 105
        spacing: 14
        Repeater {
          model: Math.max(4, root.typed.length)
          delegate: Rectangle {
            required property int index
            readonly property bool on: index < root.typed.length
            width: 12; height: 12; radius: 6
            color: on ? "white" : "transparent"
            border.width: 1.5; border.color: Qt.rgba(1, 1, 1, on ? 1 : 0.55)
          }
        }
      }
      Grid {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 136
        columns: 3
        spacing: 8
        Repeater {
          model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "erase"]
          delegate: Item {
            id: key
            required property string modelData
            readonly property bool isErase: modelData === "erase"
            function tap() {
              if (isErase) root.erase();
              else root.type(modelData);
            }
            width: 76; height: 46
            enabled: modelData !== ""
            Accessible.role: Accessible.Button
            Accessible.name: isErase ? "Delete" : modelData
            Accessible.onPressAction: tap()
            Glass {
              anchors.fill: parent
              ribbon: ribbon
              radius: 12
              lift: press.pressed ? 0.12 : 0
              visible: key.enabled && !key.isErase
            }
            Words {
              anchors.fill: parent
              text: key.isErase ? "" : key.modelData
              color: "white"
              font.weight: Font.Medium; font.pixelSize: 21
            }
            Image {
              anchors.centerIn: parent
              visible: key.isErase
              opacity: press.pressed ? 0.6 : 1
              width: 22; height: 22; sourceSize: Qt.size(66, 66)
              source: key.isErase ? "erase.svg" : ""
            }
            MouseArea { id: press; anchors.fill: parent; onClicked: key.tap() }
          }
        }
      }
      Row {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 414
        spacing: 10
        Pill {
          label: "Restart"
          onChosen: sddm.reboot()
        }
        Pill {
          label: "Sign in"
          main: true
          ready: root.ready
          onChosen: root.signIn()
        }
      }
    }
  }

  component Words: Text {
    width: parent.width
    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
    font.family: "Inter"
  }

  component Pill: Item {
    id: pill
    property string label
    property bool main: false
    property bool ready: true
    signal chosen
    function tap() { if (ready) chosen(); }
    width: name.implicitWidth + 44; height: 38
    activeFocusOnTab: true
    Keys.onSpacePressed: tap()
    Keys.onReturnPressed: tap()
    Keys.onEnterPressed: tap()
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: tap()
    Glass {
      anchors.fill: parent
      ribbon: ribbon
      radius: height / 2
      lift: touch.pressed ? 0.12 : 0
      visible: !pill.main
    }
    Rectangle {
      anchors.fill: parent
      radius: height / 2
      visible: pill.main
      color: Qt.rgba(1, 1, 1, !pill.ready ? 0.2 : touch.pressed ? 0.8 : 1)
    }
    Rectangle {
      anchors { fill: parent; margins: -4 }
      radius: height / 2
      visible: pill.activeFocus
      color: "transparent"
      border { width: 2; color: "white" }
    }
    Text {
      id: name
      anchors.centerIn: parent
      text: pill.label
      color: !pill.main ? "white" : pill.ready ? "#1C1D1F" : Qt.rgba(1, 1, 1, 0.55)
      font.family: "Inter"; font.weight: pill.main ? Font.DemiBold : Font.Medium; font.pixelSize: 15
    }
    MouseArea { id: touch; anchors.fill: parent; onClicked: pill.tap() }
  }
}
