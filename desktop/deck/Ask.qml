pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Polkit
import "." as Deck

// Questions and PIN prompts, one at a time, for programs and for our own panels. AskWindow
// shows them. Programs reach this through a socket: see /usr/libexec/thor/questions.
Singleton {
  id: root
  // {kind, title, text, buttons, main, cancel, value, asker, reply}, see `ask`.
  property var waiting: []
  // The first setup can't be left, so the others wait for it.
  readonly property var current: Deck.Account.shown ? null : waiting[0] ?? null
  readonly property bool shown: current !== null
  readonly property bool takesPin: current?.kind === "pin"
  // A PIN that is being checked.
  property bool busy: false
  property string error: ""
  property string typed: ""
  // What was meant for the window below must not answer.
  readonly property bool complete: !settling.running && !busy && typed.length >= Deck.Account.least

  onCurrentChanged: {
    typed = error = "";
    busy = false;
    if (!current) return;
    settling.restart();
    // Digits take the place of the letters, and nothing else may be over this.
    Deck.State.close();
  }
  Timer { id: settling; interval: 400 }

  // kind: "question", "text", "password" or "pin". The last three have something typed.
  // buttons: from left to right. main and cancel say which is the white one, also for
  // Enter, and which is for Escape.
  // reply: called with the number of the button and what was typed, unless it is withdrawn.
  function ask(request) {
    const kind = ["question", "text", "password", "pin"].includes(request.kind) ? request.kind : "question";
    const buttons = Array.isArray(request.buttons) && request.buttons.length ? request.buttons.map(String) : ["OK"];
    const button = (number, usual) => Number.isInteger(number) && number >= 0 && number < buttons.length ? number : usual;
    const full = {kind, buttons, title: String(request.title ?? ""), text: String(request.text ?? ""),
      value: String(request.value ?? ""), main: button(request.main, buttons.length - 1),
      cancel: button(request.cancel, 0), asker: request.asker ?? null, reply: request.reply};
    waiting = waiting.concat(full);
    return full;
  }
  function withdraw(asker) {
    if (waiting.some(request => request.asker === asker)) waiting = waiting.filter(request => request.asker !== asker);
  }
  function answer(button, text = "") {
    if (!shown || settling.running) return;
    const request = current;
    if (busy && button !== request.cancel) return;
    // The system checks it, and may ask again.
    if (request.asker === polkit && button !== request.cancel) {
      busy = true;
      error = "";
      secret = text;
      send();
      return;
    }
    waiting = waiting.slice(1);
    request.reply(button, text);
  }
  function leave() {
    if (shown) answer(current.cancel);
  }
  function type(digit) {
    if (busy || !/^[0-9]$/.test(digit) || typed.length >= Deck.Account.most) return;
    error = "";
    typed += digit;
  }
  function erase() { if (!busy) typed = typed.slice(0, -1); }
  function enter() { if (complete) answer(current.main, typed); }

  // The system asks for the PIN before a program may change it.
  property string secret: ""
  function send() {
    if (!busy || !polkit.flow?.isResponseRequired) return;
    const text = secret;
    secret = "";
    polkit.flow.submit(text);
  }
  PolkitAgent {
    id: polkit
    onAuthenticationRequestStarted: {
      const own = flow.identities.find(identity => !identity.isGroup && identity.string === Quickshell.env("USER"));
      if (own) flow.selectedIdentity = own;
      const pin = Deck.Account.hasPin;
      root.ask({kind: pin ? "pin" : "password", title: pin ? "Enter your PIN" : "Enter your password",
        buttons: ["Cancel", "Continue"], asker: polkit, reply: () => flow.cancelAuthenticationRequest()});
    }
    // It is done, or whatever wanted it is gone.
    onIsActiveChanged: if (!isActive) root.withdraw(polkit)
    onIsRegisteredChanged: if (!isRegistered) console.warn("Another program shows the PIN prompts")
  }
  Connections {
    target: polkit.flow
    function onIsResponseRequiredChanged() { root.send(); }
    function onAuthenticationFailed() {
      if (root.current?.asker !== polkit) return;
      root.busy = false;
      root.typed = "";
      root.error = root.takesPin ? "Wrong PIN" : "Wrong password";
    }
  }
  // Such as that it takes no PIN for some minutes.
  readonly property string note: current?.asker === polkit && polkit.flow?.supplementaryIsError
      ? polkit.flow.supplementaryMessage : ""

  SocketServer {
    active: true
    path: Quickshell.env("XDG_RUNTIME_DIR") + "/thor/ask"
    handler: Socket {
      id: socket
      onConnectedChanged: if (!connected) root.withdraw(socket)
      parser: SplitParser {
        onRead: line => {
          let request = null;
          try { request = JSON.parse(line); }
          catch (e) { console.warn("Question:", e); }
          if (!request || typeof request !== "object") { socket.connected = false; return; }
          root.ask(Object.assign(request, {asker: socket, reply: (button, text) => {
            socket.write(JSON.stringify({button, text}) + "\n");
            socket.flush();
          }}));
        }
      }
    }
  }

  IpcHandler {
    target: "ask"
    function kind(): string { return root.current?.kind ?? ""; }
    function title(): string { return root.error || (root.current?.title ?? ""); }
  }
}
