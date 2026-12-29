pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "." as Deck
import "../settings/system" as System
import "../wifi" as Wifi

// The first setup, and later changes of the name and the PIN: see Setup. The PIN is the
// account's password and Android's screen lock, /usr/libexec/thor/account sets it.
Singleton {
  id: root
  // The steps that are left, the current one first. Nothing shows without any.
  property var steps: []
  property var done: []
  readonly property string step: steps[0] ?? ""
  readonly property bool shown: step !== ""
  // Later changes can be left, the setup can't.
  property bool first: false
  property string name: ""
  property string error: ""
  property bool busy: false
  // Who goes back to an earlier step stays there.
  property bool returned: false
  // The way out if the PIN can't be saved.
  property bool failed: false
  property bool hasPin: true
  // Whether Android is, or will be, on this Thor.
  property bool android: true
  readonly property int least: 4
  readonly property int most: 8

  property string pin: ""
  property string old: ""
  property string typed: ""

  // The person's name is empty until the setup asked for it.
  readonly property string factoryName: "armada game user"
  Process {
    id: look
    running: true
    command: ["sh", "-c", `getent passwd armada | cut -d: -f5
      [ ! -e /var/lib/thor/pin ]; echo $?
      [ ! -e /var/lib/thor/android-removed ]; echo $?
      [ -e /etc/localtime ]; echo $?`]
    stdout: StdioCollector {
      onStreamFinished: {
        const [name, noPin, android, zone] = text.split("\n");
        root.name = name === root.factoryName ? "" : name;
        root.android = android === "0";
        root.hasPin = noPin !== "0";
        if (noPin === "0") root.begin(true, (zone === "0" ? [] : ["zone"]).concat("name", "pin", "again", "end"), true);
      }
    }
  }
  function begin(first, steps, network = false) {
    if (shown) return;
    forget();
    root.first = first;
    failed = returned = false;
    done = [];
    root.steps = (network ? ["network"] : []).concat(steps);
  }
  function changeName() { begin(false, ["name"]); }
  function changePin() { begin(false, (hasPin ? ["old"] : []).concat("pin", "again")); }
  function forget() { pin = old = typed = error = ""; }

  function next() {
    failed = false;
    returned = false;
    error = typed = "";
    done = done.concat(step);
    steps = steps.slice(1);
    if (!shown) forget();
  }
  readonly property bool canGoBack: !busy && step !== "end" && (done.length > 0 || !first)
  function back() {
    if (!canGoBack) return;
    error = typed = "";
    if (!done.length) { leave(); return; }
    // This took the place of repeating the PIN.
    if (step === "old") steps = ["again"].concat(steps.slice(1));
    steps = [done[done.length - 1]].concat(steps);
    done = done.slice(0, -1);
    returned = true;
  }
  function leave() {
    steps = [];
    forget();
  }

  // A key of the pad or of a keyboard. An old password may have letters.
  function type(text) {
    if (busy || !text) return;
    if (step === "old" ? text < " " || typed.length >= 64 : !/^[0-9]$/.test(text) || typed.length >= most) return;
    error = "";
    typed += text;
  }
  function erase() { if (!busy) typed = typed.slice(0, -1); }
  readonly property bool complete: !busy && (step === "old" ? typed !== "" : typed.length >= least)
  function enter() {
    if (!complete) return;
    if (step === "old") {
      old = typed;
      // In the setup, the PIN is chosen already. Otherwise this only checks the old one.
      save(pin ? {pin: pin, old: old} : {old: old});
    } else if (step === "pin") {
      pin = typed;
      next();
    } else if (typed === pin) {
      save({pin: pin, old: old});
    } else {
      pin = "";
      back();
      error = "They weren't the same. Choose it again.";
    }
  }
  function setName(text) {
    const name = text.trim();
    if (!name || busy) return;
    if (name === root.name) next();
    else save({name: name});
  }

  function save(what) {
    if (busy) return;
    busy = true;
    error = "";
    helper.asked = what;
    helper.stdinEnabled = true;
    helper.running = true;
  }
  Process {
    id: helper
    property var asked: ({})
    command: ["pkexec", "/usr/libexec/thor/account"]
    stdout: StdioCollector { id: answer }
    onStarted: {
      write(JSON.stringify(asked) + "\n");
      stdinEnabled = false;
    }
    onExited: code => {
      const what = asked;
      asked = {};
      root.busy = false;
      if (code === 0) {
        if (what.name) root.name = what.name;
        if (what.pin) root.hasPin = true;
        root.next();
        return;
      }
      let why = "failed";
      try { why = JSON.parse(answer.text).error; }
      catch (e) { console.warn("Account:", e); }
      if (why === "old") root.askOld(!!what.old);
      else if (why === "name") root.error = "Leave out : and , please.";
      else {
        root.error = "This didn't work. Try again.";
        root.failed = true;
        root.typed = "";
      }
    }
  }
  // The password isn't the one that every Thor comes with, or this wasn't it.
  function askOld(wrong) {
    const rest = steps.filter(step => step !== "old" && step !== "again");
    old = typed = "";
    if (first) {
      steps = ["old"].concat(rest);
    } else if (step !== "old") {
      steps = ["old", "pin", "again"];
      done = [];
      pin = "";
    }
    error = wrong ? "That wasn't it." : "";
  }

  // Networks and time zones, as Settings has them.
  Binding { target: Wifi.State; property: "panelOpen"; value: true; when: root.step === "network" }
  readonly property bool online: Wifi.State.wiredConnected || Wifi.State.wifiConnected
  // A Thor that knows a network connects by itself, some seconds after its start.
  Timer {
    interval: 1200
    running: root.step === "network" && root.online && !root.returned && !Wifi.State.captivePortal
    onTriggered: root.next()
  }
  property var zones: []
  onStepChanged: if (step === "zone" && !zones.length) load.running = true
  Process {
    id: load
    command: ["python3", System.State.helper, "load"]
    stdout: StdioCollector {
      onStreamFinished: {
        try { root.zones = JSON.parse(text).timezones.sort((a, b) => a.label.localeCompare(b.label)); }
        catch (e) {
          console.warn("Time zones:", e);
          root.error = "The list can't be read. Settings can change it later.";
          root.failed = true;
        }
      }
    }
  }
  function setZone(id) {
    if (busy) return;
    busy = true;
    error = "";
    zone.command = ["timedatectl", "set-timezone", id];
    zone.running = true;
  }
  Process {
    id: zone
    onExited: code => {
      root.busy = false;
      if (code) { root.error = "This didn't work. Settings can change it later."; root.failed = true; return; }
      Date.timeZoneUpdated();
      root.next();
    }
  }

  IpcHandler {
    target: "account"
    function step(): string { return root.step; }
    function changePin(): void { root.changePin(); }
    function changeName(): void { root.changeName(); }
  }
}
