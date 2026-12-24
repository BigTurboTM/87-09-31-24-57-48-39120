.pragma library

// The layout and feel of a Moonlight client's pad for the same screen: letters as
// wide as the screen allows, and the trackpad a strip above them.

// Linux key codes on a US layout.
const SHIFT = 42, CTRL = 29, ALT = 56;
const codes = {
  Esc: 1, Tab: 15, Bksp: 14, Del: 111, Enter: 28, Space: 57,
  Left: 105, Up: 103, Down: 108, Right: 106, Home: 102, End: 107, PgUp: 104, PgDn: 109,
  F1: 59, F2: 60, F3: 61, F4: 62, F5: 63, F6: 64, F7: 65, F8: 66, F9: 67, F10: 68, F11: 87, F12: 88
};
const actions = ["Apps", "Overview", "Resize", "Close"];
const modifiers = {Shift: SHIFT, Ctrl: CTRL, Alt: ALT};
const labels = {Left: "\u2190", Up: "\u2191", Down: "\u2193", Right: "\u2192", Space: ""};
// The keys that type two characters each, with the code of the first in a run.
const pairs = [
  [2, "1234567890-=", "!@#$%^&*()_+"], [16, "qwertyuiop[]", "QWERTYUIOP{}"],
  [30, "asdfghjkl;'`", "ASDFGHJKL:\"~"], [43, "\\zxcvbnm,./", "|ZXCVBNM<>?"]
];

function key(name) {
  if (modifiers[name]) return {kind: "modifier", label: name, code: modifiers[name], named: true};
  if (name === "123" || name === "abc") return {kind: "page", label: name, named: true};
  if (actions.includes(name)) return {kind: "action", label: name, named: true};
  if (codes[name]) return {kind: "key", label: labels[name] ?? name, code: codes[name], named: true};
  for (const [first, plain, shifted] of pairs) {
    const at = plain.indexOf(name), shiftedAt = shifted.indexOf(name);
    if (at >= 0) return {kind: "key", label: name, shiftedLabel: shifted[at], code: first + at};
    // Only there with Shift held, such as "!" on the second page.
    if (shiftedAt >= 0) return {kind: "key", label: name, code: first + shiftedAt, addsShift: true};
  }
  throw new Error("Unknown key: " + name);
}

// Key names with an optional width. "_" is a gap.
const letters = [
  "1 2 3 4 5 6 7 8 9 0",
  "q w e r t y u i o p",
  "_:0.5 a s d f g h j k l _:0.5",
  "Shift:1.5 z x c v b n m Bksp:1.5",
  "123:1.4 Ctrl:1.2 Alt:1.1 , Space:3.6 . Enter:1.7"
];
const symbols = [
  "F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12",
  "! @ # $ % ^ & * ( )",
  "- = [ ] \\ ; ' ` / ?",
  "Shift:1.5 Home End PgUp PgDn : \" Del Bksp:1.5",
  "abc:1.4 Ctrl:1.2 Alt:1.1 Left Up Down Right Space:1.6 Enter:1.7"
];
// The columns beside the trackpad, from the left. Close is in the top right corner.
const stripLeft = [["Esc", "Tab"]], stripRight = [["Apps", "Overview"], ["Close", "Resize"]];
const stripShare = 0.22;

function rowCells(row) {
  return row.split(" ").map(cell => {
    // A lone ":" is a key; "Shift:1.5" is a key and its width.
    const colon = cell.lastIndexOf(":");
    const name = colon > 0 ? cell.slice(0, colon) : cell;
    return {name: name, weight: colon > 0 ? Number(cell.slice(colon + 1)) : 1};
  });
}

// Where everything goes: {keys: [{key, x, y, width, height}], trackpad: {x, y, width, height}, rows: {...}}.
// The "apps" page has no keys below the trackpad.
function arrange(width, height, page) {
  const unit = Math.min(width, height) / 100, margin = 1.8 * unit, gap = unit;
  const right = width - margin, bottom = height - margin;
  const keys = [];
  const add = (name, x, y, w, h) => keys.push({key: key(name), x: x, y: y, width: w, height: h});

  const stripHeight = (bottom - margin) * stripShare, side = 13 * unit;
  const sideHeight = (stripHeight - gap) / 2;
  const addColumn = (names, x) => names.forEach((name, i) => add(name, x, margin + i * (sideHeight + gap), side, sideHeight));
  stripLeft.forEach((names, i) => addColumn(names, margin + i * (side + gap)));
  stripRight.forEach((names, i) => addColumn(names, right - (stripRight.length - i) * (side + gap) + gap));
  const padLeft = margin + stripLeft.length * (side + gap), padRight = right - stripRight.length * (side + gap);

  const rowsTop = margin + stripHeight + 2 * gap;
  const rows = page === "apps" ? [] : page === "symbols" ? symbols : letters;
  let y = rowsTop;
  const rowHeight = (bottom - y - gap * (rows.length - 1)) / rows.length;
  for (const row of rows) {
    const cells = rowCells(row);
    const weights = cells.reduce((sum, cell) => sum + cell.weight, 0);
    const perWeight = (right - margin - gap * (cells.length - 1)) / weights;
    let x = margin;
    for (const cell of cells) {
      if (cell.name !== "_") add(cell.name, x, y, perWeight * cell.weight, rowHeight);
      x += perWeight * cell.weight + gap;
    }
    y += rowHeight + gap;
  }
  return {
    keys: keys,
    trackpad: {x: padLeft, y: margin, width: padRight - padLeft, height: stripHeight},
    rows: {x: margin, y: rowsTop, width: right - margin, height: bottom - rowsTop}
  };
}

function contains(area, x, y) {
  return x >= area.x && x < area.x + area.width && y >= area.y && y < area.y + area.height;
}

// The nearest key, so that a touch in a gap still types.
function indexAt(keys, x, y) {
  let nearest = -1, best = Infinity;
  keys.forEach((area, i) => {
    const dx = Math.max(0, area.x - x, x - area.x - area.width);
    const dy = Math.max(0, area.y - y, y - area.y - area.height);
    if (dx * dx + dy * dy < best) {
      best = dx * dx + dy * dy;
      nearest = i;
    }
  });
  return nearest;
}

// Turns touches on keys into key events. A modifier held with another key acts
// like a real one. Tapped on its own it stays down for the next key, and
// tapping it again lets it go.
function Keyboard(send) {
  const down = new Set();     // modifiers that programs see as down
  const latched = new Set();  // modifiers waiting for the next key
  const spent = new Set();    // latched ones that a key has used and that go up with it
  const held = new Map();     // modifiers under a finger, and whether a key was pressed meanwhile
  const pressed = new Map();  // keys that are down, and whether they brought Shift

  const modifierDown = code => { if (!down.has(code)) { down.add(code); send(code, true); } };
  const modifierUp = code => { if (down.delete(code)) send(code, false); };
  const releaseSpent = () => { spent.forEach(modifierUp); spent.clear(); };

  this.isActive = code => down.has(code) && !spent.has(code);

  this.press = key => {
    if (key.kind === "modifier") {
      if (spent.delete(key.code)) modifierUp(key.code);
      const wasLatched = latched.delete(key.code);
      if (!wasLatched) modifierDown(key.code);
      // A second tap ends the latch, so treat it as already used.
      held.set(key.code, wasLatched);
      return;
    }
    // Two fingers on the same key are one press.
    if (pressed.has(key.code)) return;
    // The next letter must not get a modifier that the previous one used up.
    releaseSpent();
    Array.from(held.keys()).forEach(code => held.set(code, true));
    latched.forEach(code => spent.add(code));
    latched.clear();
    const addShift = !!key.addsShift && !down.has(SHIFT);
    if (addShift) modifierDown(SHIFT);
    pressed.set(key.code, addShift);
    send(key.code, true);
  };

  this.release = key => {
    if (key.kind === "modifier") {
      const used = held.get(key.code);
      if (!held.delete(key.code)) return;
      if (used) modifierUp(key.code);
      else latched.add(key.code);
      return;
    }
    const addedShift = pressed.get(key.code);
    if (!pressed.delete(key.code)) return;
    send(key.code, false);
    if (addedShift) modifierUp(SHIFT);
    releaseSpent();
  };

  this.releaseAll = () => {
    pressed.forEach((addedShift, code) => send(code, false));
    down.forEach(code => send(code, false));
    for (const all of [pressed, down, latched, spent, held]) all.clear();
  };
}
