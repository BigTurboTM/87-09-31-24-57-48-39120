pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// What thor-update found and is doing. It writes the file, this only reads it.
Singleton {
  id: root
  property var saved: ({})
  property string problem: ""
  readonly property string version: saved.version || ""
  readonly property string latest: saved.latest || ""
  readonly property bool checking: check.running
  readonly property bool installing: !!saved.installing || starting.running
  readonly property bool available: !!saved.available && !installing
  readonly property bool restart: !!saved.waiting && !available && !installing
  // Something to do in Settings.
  readonly property bool pending: available || restart || installing
  readonly property string summary: installing ? "Installing" + (saved.percent != null ? " " + saved.percent + "%" : "")
      : available ? "Update available" : restart ? "Restart to finish" : latest ? "Up to date" : ""

  function look() {
    if (checking || installing) return;
    problem = "";
    check.running = true;
  }

  // When the page opens. A look from minutes ago is still good.
  function lookIfOld() {
    if (Date.now() / 1000 - (saved.checked || 0) > 600) look();
  }

  function install() {
    if (installing) return;
    problem = "";
    starting.restart();
    Quickshell.execDetached(["systemctl", "--user", "start", "thor-update-install.service"]);
  }

  // Until thor-update says that it is installing.
  Timer { id: starting; interval: 5000 }

  Process {
    id: check
    command: ["thor-update", "status"]
    stderr: StdioCollector { id: complaint }
    onExited: code => {
      // Its own words are one line. Anything else is for the log.
      const said = complaint.text.trim().match(/^thor-update: (.+)$/);
      if (code !== 0 && !said) console.warn("Updates:", complaint.text);
      root.problem = code === 0 ? "" : said ? said[1] : "Could not look for updates.";
    }
  }

  // Forgets what a restart changed, and makes sure that there is a file to watch.
  Process {
    running: true
    command: ["thor-update", "saved"]
    onExited: file.reload()
  }

  FileView {
    id: file
    path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/thor/update.json"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: {
      try { root.saved = JSON.parse(text()); }
      catch (e) { console.warn("Updates:", e); return; }
      if (root.saved.installing || root.saved.error) starting.stop();
    }
  }
}
