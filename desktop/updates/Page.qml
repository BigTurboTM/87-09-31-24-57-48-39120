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
      text: root.now.installing ? "Installing. You can keep using the Thor."
          : root.problem ? root.problem
          : root.now.restart ? "Restart to use the update."
          : root.now.available ? "An update is ready."
          : root.now.checking ? "Looking for updates…"
          : root.now.latest ? "You have the newest version." : ""
      color: root.problem && !root.now.installing ? Shell.Theme.colors.errorText : Shell.Theme.colors.secondText
      font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.secondSize; lineHeight: 1.2
    }
    Item { width: 1; height: 6 }
    // How far it is.
    Rectangle {
      visible: root.now.installing
      width: parent.width; height: 5; radius: height / 2
      color: Shell.PanelStyle.sliderTrack
      Rectangle {
        width: Math.max(parent.height, parent.width * (root.now.saved.percent || 0) / 100); height: parent.height; radius: height / 2
        color: Shell.PanelStyle.accent
      }
    }
    Shell.ActionButton {
      objectName: "updatesButton"
      visible: !root.now.installing
      width: parent.width
      interactive: !root.now.checking
      main: root.now.available || root.now.restart
      text: root.now.restart ? "Restart" : root.now.available ? "Install" : "Check for updates"
      onClicked: root.act()
    }
  }
}
