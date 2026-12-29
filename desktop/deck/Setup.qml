pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell
import "../settings/system" as System
import "../wifi" as Wifi

// The first setup, one question at a time, over everything else on the top screen.
// Settings uses its last steps to change the name or the PIN: see Account.
PanelWindow {
  id: root
  readonly property var account: Deck.Account
  readonly property string step: account.step
  readonly property bool pins: ["old", "pin", "again"].includes(step)

  readonly property var words: ({
    network: {title: "Connect to Wi-Fi", text: "Android and updates come over it."},
    zone: {title: "Where are you?", text: "Pick a city in your time zone."},
    name: {title: account.first ? "What's your name?" : "Your name",
      text: "It's only shown on this Thor."},
    old: account.first
      ? {title: "Your current password", text: "This account already has one. Type it on the keyboard once, and the PIN replaces it."}
      : {title: "Your current PIN", text: ""},
    pin: {title: account.first ? "Choose a PIN" : "Choose a new PIN",
      text: "4 to 8 digits. It's your password on this Thor" + (account.android ? ", and unlocks passkeys in Android apps." : ".")},
    again: {title: "Once more", text: "Enter the same PIN again."},
    end: {title: account.name ? "Welcome, " + account.name : "Welcome",
      text: account.android ? "Android sets itself up in the background with the same PIN, and tells you when it's ready." : "Everything is set up."}
  })[step] ?? {title: "", text: ""}

  visible: account.shown
  color: "#1B1B1C"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-setup"
  WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // Otherwise it would take the taps on the on-screen keyboard.
  margins.bottom: Deck.Keyboard.height

  onStepChanged: Qt.callLater(focusStep)
  onVisibleChanged: if (visible) Qt.callLater(focusStep)
  function focusStep() {
    guide.used = false;
    if (part.item?.focusFirst) part.item.focusFirst();
    else sheet.forceActiveFocus();
  }

  Item {
    id: sheet
    anchors.centerIn: parent
    width: Math.min(700, root.width - 48)
    height: Math.min(400, root.height - 32)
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

    Column {
      id: left
      width: 300
      anchors.top: parent.top
      anchors.topMargin: 24
      spacing: 10
      Text {
        objectName: "setupTitle"
        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: root.words.title
        color: Shell.Theme.colors.text
        font.family: Shell.Theme.titleFontFamily; font.weight: Font.DemiBold; font.pixelSize: 27; font.letterSpacing: -0.4
      }
      Text {
        width: parent.width; wrapMode: Text.Wrap; visible: text !== ""
        text: root.words.text
        color: Shell.Theme.colors.text; opacity: 0.65
        font.family: Shell.Theme.fontFamily; font.pixelSize: 15; lineHeight: 1.25
      }
      Text {
        objectName: "setupError"
        width: parent.width; wrapMode: Text.Wrap; visible: text !== ""
        text: root.account.error || (root.step === "network" && Wifi.State.phase !== "idle" ? Wifi.State.statusText : "")
        color: root.account.error || Wifi.State.phase === "failed" ? Shell.Theme.colors.errorText : Shell.Theme.colors.secondText
        font.family: Shell.Theme.fontFamily; font.pixelSize: 14; lineHeight: 1.2
      }
    }
    Row {
      anchors.bottom: parent.bottom
      anchors.bottomMargin: 24
      spacing: 8
      Button {
        objectName: "setupBack"
        visible: root.account.canGoBack
        label: root.account.done.length ? "Back" : "Cancel"
        onChosen: root.account.back()
      }
      Button {
        objectName: "setupNext"
        visible: !root.pins && root.step !== "zone"
        primary: root.step !== "network" || root.account.online
        ready: root.step !== "name" || !root.account.busy && (part.item?.text ?? "").trim() !== ""
        label: root.step === "end" ? "Start" : root.step === "name" && !root.account.first ? "Save"
            : root.step === "network" && !root.account.online ? "Skip for now" : "Continue"
        onChosen: root.go()
      }
      Button {
        objectName: "setupSkip"
        visible: root.account.failed && root.account.first && root.step !== "network" && root.step !== "end"
        label: "Skip for now"
        onChosen: {
          root.account.failed = false;
          if (root.step === "zone") root.account.next();
          else root.account.leave();
        }
      }
    }

    Loader {
      id: part
      anchors.right: parent.right
      width: 320
      height: parent.height
      active: root.visible
      sourceComponent: ({network: networkPart, zone: zonePart, name: namePart})[root.step] ?? (root.pins ? pinPart : null)
    }
  }

  // Continue, for the button and for Enter.
  function go() {
    if (pins) account.enter();
    else if (step === "name") account.setName(part.item.text);
    else if (step === "network" || step === "end") account.next();
  }

  component Button: Rectangle {
    id: button
    property string label
    property bool primary: false
    property bool ready: true
    signal chosen
    function tap() { if (ready) chosen(); }
    width: Math.max(96, text.width + 36); height: 40; radius: 12
    color: press.pressed && ready ? Shell.PanelStyle.drawerHover : primary ? Shell.PanelStyle.accent : Shell.PanelStyle.drawerFill
    opacity: ready ? 1 : 0.35
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: tap()
    Text {
      id: text
      anchors.centerIn: parent
      text: button.label
      color: button.primary && !press.pressed ? Shell.PanelStyle.accentText : Shell.Theme.colors.text
      font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: 15
    }
    MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: button.tap() }
  }

  Component {
    id: pinPart
    Item {
      Deck.PinPad { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter }
    }
  }

  Component {
    id: namePart
    Item {
      readonly property alias text: field.text
      function focusFirst() { field.focusEditor(); }
      Shell.Field {
        id: field
        objectName: "setupName"
        y: 24; width: parent.width
        placeholderText: "Name"
        Component.onCompleted: text = root.account.name
        onAccepted: root.go()
      }
    }
  }

  Component {
    id: zonePart
    Item {
      readonly property string query: search.text.trim().toLowerCase()
      readonly property var rows: root.account.zones.filter(zone => (zone.search + " " + zone.id).toLowerCase().replace(/_/g, " ").includes(query))
      function focusFirst() { search.focusEditor(); }
      Shell.Field {
        id: search
        y: 24; width: parent.width
        placeholderText: "Search"
        onAccepted: if (parent.query && parent.rows.length) root.account.setZone(parent.rows[0].id)
      }
      List {
        y: 76; width: parent.width; height: parent.height - y
        model: parent.rows
        delegate: Line {
          required property var modelData
          label: modelData.label
          note: modelData.offset
          onChosen: root.account.setZone(modelData.id)
        }
      }
    }
  }

  Component {
    id: networkPart
    Item {
      id: networks
      // The one whose password is asked for.
      property var chosen: null
      function pick(network) {
        chosen = null;
        if (network.connected) root.account.next();
        else if (network.enterprise && !network.known) root.account.error = "Networks with a user name are set up later, in the sidebar.";
        else if (network.locked && !network.known) chosen = network;
        else Wifi.State.connectNetwork(network.ssid, "", false);
      }
      List {
        y: 24; width: parent.width; height: parent.height - y
        visible: !networks.chosen
        model: Wifi.State.enabled ? Wifi.State.networks.filter(network => network.ssid) : []
        delegate: Line {
          required property var modelData
          label: modelData.ssid
          note: modelData.connected ? "Connected" : modelData.known ? "Known" : modelData.locked ? "" : "Open"
          bars: modelData.bars
          onChosen: networks.pick(modelData)
        }
      }
      Text {
        y: 34; visible: !networks.chosen && Wifi.State.enabled && !Wifi.State.networks.length
        text: "Looking for networks…"
        color: Shell.Theme.colors.text; opacity: 0.65
        font.family: Shell.Theme.fontFamily; font.pixelSize: 15
      }
      Line {
        y: 24; width: parent.width
        visible: !Wifi.State.enabled
        label: "Wi-Fi is off"; note: "Turn on"
        onChosen: Wifi.State.setWifiEnabled(true)
      }
      Column {
        y: 24; width: parent.width; spacing: 10
        visible: !!networks.chosen && Wifi.State.enabled
        Line {
          width: parent.width
          label: networks.chosen?.ssid ?? ""
          note: "Change"
          bars: networks.chosen?.bars ?? 0
          onChosen: networks.chosen = null
        }
        Shell.Field {
          id: password
          objectName: "setupWifiPassword"
          width: parent.width; password: true
          placeholderText: "Password"
          onVisibleChanged: { text = ""; if (visible) focusEditor(); else sheet.forceActiveFocus(); }
          onAccepted: join.tap()
        }
        Button {
          id: join
          primary: true
          ready: password.text.length > 0 && Wifi.State.phase !== "connecting"
          label: "Connect"
          onChosen: Wifi.State.connectNetwork(networks.chosen.ssid, password.text, false)
        }
      }
    }
  }

  component List: ListView {
    id: list
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    spacing: 2
    // The guide moves through it.
    keyNavigationEnabled: false
    Shell.ScrollWheel { view: list }
  }
  component Line: Rectangle {
    id: line
    property string label
    property string note
    property int bars: 0
    signal chosen
    function tap() { chosen(); }
    width: ListView.view?.width ?? 0
    height: 42; radius: 10
    color: press.pressed ? Shell.PanelStyle.drawerHover : Shell.PanelStyle.controlFill
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: tap()
    Wifi.SignalIcon { x: 12; anchors.verticalCenter: parent.verticalCenter; visible: line.bars > 0; bars: line.bars }
    Text {
      x: line.bars > 0 ? 42 : 14
      width: note.x - x - 8; anchors.verticalCenter: parent.verticalCenter
      text: line.label; textFormat: Text.PlainText; elide: Text.ElideRight
      color: Shell.Theme.colors.text
      font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: 15
    }
    Text {
      id: note
      x: parent.width - width - 14; anchors.verticalCenter: parent.verticalCenter
      text: line.note
      color: Shell.Theme.colors.secondText; opacity: 0.8
      font.family: Shell.Theme.fontFamily; font.pixelSize: 13
    }
    MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: line.tap() }
  }
}
