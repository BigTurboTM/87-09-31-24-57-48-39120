pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../settings/appearance" as Appearance

// One level for both screens. The bottom panel is dimmer, so it is set higher.
Singleton {
  id: root
  readonly property string helper: Quickshell.shellDir + "/settings/appearance/control.py"
  readonly property string primary: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property real ratio: Number(Quickshell.env("ARMADA_SECONDARY_BACKLIGHT_SYNC_RATIO")) || 1
  property real value: 1
  property bool pending: false

  function set(level) {
    value = level;
    if (writer.running) { pending = true; return; }
    let levels = primary ? [primary, String(level)] : [];
    if (secondary) levels = levels.concat([secondary, String(Math.min(1, level * ratio))]);
    writer.command = ["sh", "-c", 'helper=$1; shift; while [ $# -gt 1 ]; do python3 "$helper" brightness "$1" "$2"; shift 2; done',
        "sh", helper].concat(levels);
    writer.running = true;
  }

  Process {
    id: writer
    onExited: if (root.pending) { root.pending = false; Qt.callLater(() => root.set(root.value)); }
  }

  Process {
    running: root.primary !== ""
    command: ["python3", root.helper, "status", root.primary]
    stdout: StdioCollector {
      onStreamFinished: {
        try {
          const level = JSON.parse(text).brightness;
          if (level !== null && level !== undefined) root.value = level;
        } catch (error) { console.warn("Brightness:", error); }
      }
    }
  }

  Connections {
    target: Appearance.State
    function onKeyboardBrightnessChanged(outputName, value) {
      if (outputName === root.primary) root.value = value;
    }
  }
}
