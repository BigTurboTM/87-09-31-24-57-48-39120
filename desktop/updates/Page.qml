import QtQuick
import ".." as Settings
import "../.." as Shell
import "../../updates" as Updates

Settings.Modal {
  id: root
  objectName: "updatesPanel"
  title: "System update"; closeLabel: "Back to System"; bodyTop: Settings.Style.pageTop
  contentHeight: fields.height + Settings.Style.pageInset
  readonly property var now: Updates.State
  readonly property string problem: now.problem || now.saved.error || ""
  onBackRequested: Settings.State.back()
  Keys.onEscapePressed: Settings.State.back()
  Component.onCompleted: now.lookIfOld()

  function act() {
    if (now.restart) Settings.State.requestSessionAction("reboot");
    else if (now.available) now.install();
    else now.look();
  }

  Column {
    id: fields
    x: Settings.Style.pageInset; width: root.width - 2 * x; spacing: Settings.Style.rowGap
    Repeater {
      model: [
        {title: "Installed", value: root.now.version || "…"},
        {title: "Newest", value: root.now.latest || (root.now.checking ? "…" : "Not known yet")}
      ]
      delegate: Settings.Field {
        required property var modelData
        width: fields.width; enabled: false
        title: modelData.title; value: modelData.value
      }
    }
    Item { width: 1; height: 6 }
    Text {
      objectName: "updatesStatus"
      width: parent.width; wrapMode: Text.Wrap
      text: root.now.installing ? "Installing. You can close Settings and keep using the Thor."
          : root.problem ? root.problem
          : root.now.restart ? "The update is installed. Restart to use it."
          : root.now.available ? "An update is ready. Your games and settings stay."
          : root.now.checking ? "Looking for updates…"
          : root.now.latest ? "You have the newest version. The Thor looks for a new one once a day." : ""
      color: root.problem && !root.now.installing ? "#ffb4ab" : Shell.Theme.colors.text
      opacity: root.problem ? 1 : 0.7
      font.family: Shell.Theme.fontFamily; font.pixelSize: 13; lineHeight: 1.2
    }
    Item { width: 1; height: 6 }
    // How far it is.
    Rectangle {
      visible: root.now.installing
      width: parent.width; height: 6; radius: 3
      color: Shell.PanelStyle.sliderTrack
      Rectangle {
        width: Math.max(parent.height, parent.width * (root.now.saved.percent || 0) / 100); height: parent.height; radius: 3
        color: Shell.PanelStyle.accent
      }
    }
    Pill {
      objectName: "updatesButton"
      visible: !root.now.installing
      width: parent.width; height: 40
      enabled: !root.now.checking; opacity: enabled ? 1 : 0.4
      primary: root.now.available || root.now.restart
      text: root.now.restart ? "Restart now" : root.now.available ? "Install update" : "Check for updates"
      border.width: activeFocus ? 2 : 0; border.color: Shell.PanelStyle.outline
      activeFocusOnTab: true
      Keys.onReturnPressed: root.act()
      Keys.onSpacePressed: root.act()
      onClicked: root.act()
    }
  }
}
