pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell
import "../wifi" as Wifi

// The first setup, one question at a time, over everything else on the top screen.
// Settings uses its last steps to change the name or the PIN: see Account.
PanelWindow {
  id: root
  readonly property var account: Deck.Account
  readonly property string step: account.step
  readonly property bool pins: account.takesPin
  readonly property var network: step === "network" ? account.network : null
  readonly property bool lists: step === "zone" || step === "network" && !network && Wifi.State.enabled
  readonly property bool fields: step === "name" || !!network || step === "old" && !pins
  readonly property bool padHere: pins && !Deck.State.hasOwnScreen

  readonly property string title: ({
    network: network ? `Enter the password for “${network.ssid}”` : "Connect to Wi-Fi",
    zone: "Pick your timezone",
    name: "Pick an account name",
    old: pins ? "Enter your current PIN" : "Enter your current password",
    pin: !account.first && account.hasPin ? "Enter a new PIN" : "Enter a PIN",
    again: "Enter your PIN again"
  })[step] ?? ""

  visible: account.shown || ribbon.opacity > 0
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-setup"
  WlrLayershell.keyboardFocus: account.shown ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // What is below gets the taps while this fades out.
  mask: account.shown ? null : nothing
  Region { id: nothing }
  // Otherwise it would take the taps on the on-screen keyboard.
  margins.bottom: Deck.Keyboard.height

  onStepChanged: Qt.callLater(focusStep)
  onNetworkChanged: Qt.callLater(focusStep)
  onVisibleChanged: if (visible) Qt.callLater(focusStep)
  function focusStep() {
    guide.used = false;
    if (part.item?.focusFirst) part.item.focusFirst();
    else sheet.forceActiveFocus();
  }

  Deck.Ribbon {
    id: ribbon
    width: parent.width
    // It stays as it is beside the on-screen keyboard.
    height: root.screen?.height ?? parent.height
    opacity: 0
    readonly property bool wanted: root.account.shown
    onWantedChanged: show()
    Component.onCompleted: show()
    function show() {
      fade.stop();
      if (wanted) opacity = 1;
      else if (opacity > 0) fade.start();
    }
    NumberAnimation { id: fade; target: ribbon; property: "opacity"; to: 0; duration: 400; easing.type: Easing.InOutQuad }
  }

  Item {
    id: sheet
    anchors.fill: parent
    visible: root.account.shown
    focus: true
    Keys.onPressed: event => {
      if (event.key === Qt.Key_Escape) root.account.back();
      else if (root.pins && (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete)) root.account.erase();
      else if (root.pins && event.text > " ") root.account.type(event.text);
      else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) press(event);
      else { guide.press(event); return; }
      event.accepted = true;
    }
    // What has the ring. Without one, Enter means Continue.
    function press(event) {
      const item = guide.used ? root.contentItem.Window.activeFocusItem : null;
      if (item?.tap) item.tap();
      else if (event.key !== Qt.Key_Space) root.go();
    }
    Deck.Guide { id: guide; area: sheet; start: part }

    Text {
      id: title
      objectName: "setupTitle"
      anchors.horizontalCenter: parent.horizontalCenter
      // Higher up where the on-screen keyboard leaves less room.
      y: root.padHere ? 36 : root.lists ? sheet.height < 400 ? 16 : note.visible ? 36 : 54
          : root.step === "network" && !root.network ? 178 : Math.max(16, Math.min(112, sheet.height - 214))
      width: Math.min(720, sheet.width - 48); height: 34
      horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
      text: root.title; textFormat: Text.PlainText; elide: Text.ElideRight
      fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18
      color: "white"
      font.family: Shell.Theme.titleFontFamily; font.weight: Font.DemiBold; font.pixelSize: 27; font.letterSpacing: -0.4
    }
    Text {
      id: note
      objectName: "setupError"
      readonly property string error: root.account.error
      anchors.horizontalCenter: parent.horizontalCenter
      y: title.y + (root.fields ? 120 : 38)
      height: 20
      visible: text !== ""
      text: error || (root.step === "pin" ? `${root.account.least} to ${root.account.most} digits` : "")
      color: error ? Shell.Theme.colors.errorText : Qt.rgba(1, 1, 1, 0.86)
      font.family: Shell.Theme.fontFamily; font.weight: error ? Font.Medium : Font.Normal; font.pixelSize: Shell.Look.textSize
    }

    Loader {
      id: part
      anchors.left: parent.left
      anchors.right: parent.right
      y: root.padHere ? 116 : root.pins ? title.y + (note.visible ? 84 : 60) : title.y + (root.lists ? note.visible ? 78 : 60 : root.fields ? 66 : 58)
      height: buttons.y - y
      active: root.account.shown
      sourceComponent: ({network: root.network ? passwordPart : Wifi.State.enabled ? networkPart : offPart,
        zone: zonePart, name: namePart, old: root.pins ? pinPart : oldPart, pin: pinPart, again: pinPart})[root.step] ?? null
    }

    Row {
      id: buttons
      anchors.horizontalCenter: parent.horizontalCenter
      y: parent.height - 64
      spacing: 10
      Button {
        objectName: "setupBack"
        visible: root.account.canGoBack
        label: root.account.done.length || root.network ? "Back" : "Cancel"
        onChosen: root.account.back()
      }
      Button {
        objectName: "setupSkip"
        visible: root.step === "network" ? !root.network && !root.account.online : root.account.failed && root.account.first
        label: "Skip"
        onChosen: root.account.skip()
      }
      Button {
        objectName: "setupNext"
        visible: root.step === "network" ? !!root.network || root.account.online : root.step !== "zone"
        main: true
        ready: root.pins ? root.account.complete
            : !root.account.busy && !(root.network && root.account.joining) && (!root.fields || (part.item?.text ?? "").trim() !== "")
        label: root.network ? root.account.joining ? "Connecting…" : "Connect"
            : root.step === "name" && !root.account.first ? "Save" : "Continue"
        onChosen: root.go()
      }
    }
  }

  // The last button, also for Enter.
  function go() {
    const text = part.item?.text ?? "";
    if (pins) account.enter();
    else if (step === "name") account.setName(text);
    else if (step === "old") account.enterPassword(text);
    else if (network) account.join(network, text);
    else if (step === "network" && account.online) account.next();
  }

  component Button: Item {
    id: button
    property string label
    property bool main: false
    property bool ready: true
    readonly property real radius: height / 2
    signal chosen
    function tap() { if (ready) chosen(); }
    width: text.width + 44; height: 38
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: tap()
    Deck.Glass { anchors.fill: parent; ribbon: ribbon; radius: button.radius; lift: press.pressed && button.ready ? 0.12 : 0 }
    Text {
      id: text
      anchors.centerIn: parent
      text: button.label
      color: Qt.rgba(1, 1, 1, button.ready ? 1 : 0.38)
      font.family: Shell.Theme.fontFamily; font.weight: button.main ? Font.DemiBold : Font.Medium; font.pixelSize: 14
    }
    MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: button.tap() }
  }

  // Pages

  component Field: Item {
    id: entry
    property alias text: field.text
    property alias name: field.objectName
    property alias password: field.password
    function focusFirst() { field.focusEditor(); }
    Deck.Glass { anchors.fill: field; ribbon: ribbon; radius: field.radius }
    Shell.Field {
      id: field
      anchors.horizontalCenter: parent.horizontalCenter
      width: 320; height: 44; radius: 12
      color: "transparent"
      textSize: 15
      onAccepted: root.go()
    }
  }
  Component {
    id: namePart
    Field { name: "setupName"; text: root.account.name }
  }
  Component {
    id: oldPart
    Field {
      id: old
      name: "setupOld"; password: true
      Connections { target: root.account; function onErrorChanged() { if (root.account.error) old.text = ""; } }
    }
  }
  Component {
    id: passwordPart
    Field {
      id: secret
      name: "setupWifiPassword"; password: true
      Connections { target: root.account; function onRefused() { secret.text = ""; } }
    }
  }

  Component {
    id: pinPart
    Item {
      Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 14
        Repeater {
          // The least that it takes is there from the start.
          model: Math.max(root.account.least, root.account.typed.length)
          delegate: Rectangle {
            required property int index
            readonly property bool on: index < root.account.typed.length
            width: 12; height: 12; radius: 6
            color: on ? "white" : "transparent"
            border.width: 1.5; border.color: Qt.rgba(1, 1, 1, on ? 1 : 0.55)
          }
        }
      }
      Loader {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 40
        active: root.padHere
        sourceComponent: Deck.PinPad { ribbon: ribbon }
      }
    }
  }

  Component {
    id: offPart
    Item {
      Button {
        objectName: "setupWifiOn"
        anchors.horizontalCenter: parent.horizontalCenter
        main: true
        label: "Turn on Wi-Fi"
        onChosen: Wifi.State.setWifiEnabled(true)
      }
    }
  }

  Component {
    id: networkPart
    Item {
      Card {
        model: Wifi.State.networks.filter(network => network.ssid)
        hint: "Searching…"
        delegate: Line {
          required property var modelData
          label: modelData.ssid
          note: root.account.joining && root.account.asked?.ssid === modelData.ssid ? "Connecting…"
              : modelData.connected ? "Connected" : modelData.known ? "Known" : modelData.locked ? "" : "Open"
          bars: modelData.bars
          onChosen: root.account.pick(modelData)
        }
      }
    }
  }

  Component {
    id: zonePart
    Item {
      readonly property string query: search.text.trim().toLowerCase()
      readonly property var rows: root.account.zones.filter(zone => (zone.search + " " + zone.id).toLowerCase().replace(/_/g, " ").includes(query))
      function focusFirst() { search.forceActiveFocus(); }
      Card {
        visible: root.account.zones.length > 0
        head: 46
        model: parent.rows
        delegate: Line {
          required property var modelData
          label: modelData.label
          note: modelData.offset
          onChosen: root.account.setZone(modelData.id)
        }
        Image {
          x: 18; y: 12; width: 18; height: 18; sourceSize: Qt.size(54, 54)
          source: Shell.Theme.icon("search.svg")
          opacity: 0.85
        }
        Text {
          x: 50; height: 42; verticalAlignment: Text.AlignVCenter
          visible: !search.text
          text: "Search"
          color: Qt.rgba(1, 1, 1, 0.6)
          font: search.font
        }
        TextInput {
          id: search
          objectName: "setupSearch"
          x: 50; width: parent.width - x - 16; height: 42
          verticalAlignment: TextInput.AlignVCenter
          clip: true
          // It needs no ring.
          readonly property bool highlighted: true
          activeFocusOnTab: true
          color: "white"
          selectionColor: Shell.PanelStyle.accentText
          font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: Shell.Look.textSize
          inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
          onAccepted: if (parent.parent.query && parent.parent.rows.length) root.account.setZone(parent.parent.rows[0].id)
        }
        Rectangle { y: 41; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.12) }
      }
    }
  }

  // A list as high as its rows, up to what there is room for.
  component Card: Item {
    id: card
    property alias model: list.model
    property alias delegate: list.delegate
    // What is above the rows takes this much.
    property real head: 0
    property string hint
    readonly property real rows: list.count ? list.count * 42 : hint ? 42 : 0
    anchors.horizontalCenter: parent.horizontalCenter
    width: 340
    height: Math.min(parent.height - 9, head + rows + (rows ? 12 : -4))
    Deck.Glass { anchors.fill: parent; ribbon: ribbon; radius: 14 }
    ListView {
      id: list
      x: 6; y: card.head + (card.head ? 0 : 1)
      width: parent.width - 12; height: card.height - y - 1
      topMargin: card.head ? 2 : 5; bottomMargin: 5
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      // The guide moves through it.
      keyNavigationEnabled: false
      onCountChanged: if (!moving) positionViewAtBeginning()
      Shell.ScrollWheel { view: list }
    }
    Text {
      x: 18; y: 6; height: 42; verticalAlignment: Text.AlignVCenter
      visible: !list.count && !card.head
      text: card.hint
      color: Shell.Look.secondOnGlass
      font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.textSize
    }
  }
  component Line: Rectangle {
    id: line
    property string label
    property string note
    property int bars: 0
    signal chosen
    function tap() { chosen(); }
    width: ListView.view?.width ?? 0
    height: 42; radius: 9
    color: Qt.rgba(1, 1, 1, press.pressed ? 0.12 : 0)
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: tap()
    Wifi.SignalIcon { x: 11; anchors.verticalCenter: parent.verticalCenter; visible: line.bars > 0; bars: line.bars }
    Text {
      x: line.bars > 0 ? 44 : 12
      width: note.x - x - 8; anchors.verticalCenter: parent.verticalCenter
      text: line.label; textFormat: Text.PlainText; elide: Text.ElideRight
      color: "white"
      font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: Shell.Look.textSize
    }
    Text {
      id: note
      x: parent.width - width - 12; anchors.verticalCenter: parent.verticalCenter
      text: line.note
      color: Shell.Look.secondOnGlass
      font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.secondSize
    }
    MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: line.tap() }
  }
}
