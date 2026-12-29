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
      [ -e /etc/localtime ]; echo $?`]
    stdout: StdioCollector {
      onStreamFinished: {
        const [name, noPin, zone] = text.split("\n");
        root.name = name === root.factoryName ? "" : name;
        root.hasPin = noPin !== "0";
        if (noPin === "0") root.begin(true, (zone === "0" ? [] : ["zone"]).concat("name", "pin", "again"), true);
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
  function forget() {
    pin = old = typed = error = "";
    network = asked = null;
  }

  function next() {
    failed = false;
    returned = false;
    error = typed = "";
    network = asked = null;
    done = done.concat(step);
    steps = steps.slice(1);
    if (!shown) forget();
  }
  readonly property bool canGoBack: !busy && (done.length > 0 || !first || network !== null)
  function back() {
    if (!canGoBack) return;
    error = typed = "";
    asked = null;
    if (network) { network = null; return; }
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
  function skip() {
    if (step === "network" || step === "zone") next();
    else leave();
  }

  // These steps take digits. What was the password before there was a PIN may have letters.
  readonly property bool takesPin: step === "pin" || step === "again" || step === "old" && !first && hasPin
  // The keyboard has only digits then.
  onTakesPinChanged: if (takesPin) Deck.State.close()
  function type(digit) {
    if (busy || !/^[0-9]$/.test(digit) || typed.length >= most) return;
    error = "";
    typed += digit;
  }
  function erase() { if (!busy) typed = typed.slice(0, -1); }
  readonly property bool complete: !busy && typed.length >= least
  function enterPassword(text) {
    if (busy || !text) return;
    old = text;
    // In the setup, the PIN is chosen already. Otherwise this only checks the old one.
    save(pin ? {pin: pin, old: old} : {old: old});
  }
  function enter() {
    if (!complete) return;
    if (step === "old") {
      enterPassword(typed);
    } else if (step === "pin") {
      pin = typed;
      next();
    } else if (typed === pin) {
      save({pin: pin, old: old});
    } else {
      pin = "";
      back();
      error = "The PINs didn’t match";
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
      else if (why === "name") root.error = "Don’t use : or ,";
      else {
        root.error = "Couldn’t save. Try again";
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
    error = !wrong ? "" : takesPin ? "Wrong PIN" : "Wrong password";
  }

  // Networks and time zones, as Settings has them.

  // The network whose password is asked for, and the one that it connects to right now.
  property var network: null
  property var asked: null
  readonly property bool joining: asked !== null
  // Its password was wrong.
  signal refused
  function pick(network) {
    if (joining) return;
    error = "";
    if (network.connected) next();
    else if (network.enterprise && !network.known) error = "Pick a network without a username";
    else if (network.locked && !network.known) root.network = network;
    else join(network, "");
  }
  function join(network, password) {
    if (joining) return;
    error = "";
    Wifi.State.connectNetwork(network.ssid, password, false);
    // It does one thing at a time.
    if (Wifi.State.phase === "connecting" && Wifi.State.pendingSsid === network.ssid) asked = network;
  }
  Connections {
    target: Wifi.State
    enabled: root.joining
    function onActionFinished(kind, success, message) {
      if (kind !== "connect") return;
      const network = root.asked;
      root.asked = null;
      if (success) { root.next(); return; }
      // A network that it knew can have another password now.
      if (Wifi.State._passwordFailed) root.network = network;
      root.error = Wifi.State._passwordFailed ? "Wrong password" : message;
      if (Wifi.State._passwordFailed) root.refused();
    }
  }
  Binding { target: Wifi.State; property: "panelOpen"; value: true; when: root.step === "network" }
  readonly property bool online: Wifi.State.wiredConnected || Wifi.State.wifiConnected
  // A Thor that knows a network connects by itself, some seconds after its start.
  Timer {
    interval: 1200
    running: root.step === "network" && root.online && !root.network && !root.joining && !root.returned && !Wifi.State.captivePortal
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
          root.error = "Couldn’t load the list";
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
      if (code) { root.error = "Couldn’t save. Try again"; root.failed = true; return; }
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
