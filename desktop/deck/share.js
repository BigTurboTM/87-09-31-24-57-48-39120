.pragma library

// Who gets the bottom screen: the keyboard, or an app that uses both screens.

// These open their second window on the top screen, or in a small size.
const usual = {
  "org.azahar_emu.Azahar": true,
  "net.kuribo64.melonDS": true,
  "info.cemu.Cemu": true,
  "Cemu": true
};

function windowsOf(windows, app) {
  return windows.filter(w => w.app === app && !w.floating).sort((a, b) => a.id - b.id);
}

// Windows have an id, an app, an output, and say whether they are floating or
// full-screen and which output they "asked" to be full-screen on. "uses" says for
// each app whether the user gave it the bottom screen (true) or kept the keyboard
// there (false). "accepted" has the windows that got the screen before.
//
// Returns the ids of the window that the bottom screen belongs to, of one that
// should be brought there, and of one that has to leave.
function decide(windows, bottom, uses, accepted) {
  const result = { guest: 0, bring: 0, leave: 0 };
  // Together with another one, it fills both screens. Alone, it's a full-screen
  // app that chose the wrong screen.
  const fillsBoth = w => w.full && windowsOf(windows, w.app).some(other =>
    other.id !== w.id && other.full && other.output !== bottom && other.asked !== bottom);
  const there = windows.filter(w => w.output === bottom).sort((a, b) => b.id - a.id);
  const guests = there.filter(w => uses[w.app] !== false && (accepted.includes(w.id) || fillsBoth(w)));
  result.guest = guests[0]?.id ?? 0;
  for (const w of windows) {
    // The user may have moved it back.
    if (uses[w.app] === false || accepted.includes(w.id) || guests.some(guest => guest.app === w.app)) continue;
    const second = uses[w.app] === true && windowsOf(windows, w.app)[1]?.id === w.id;
    if (second || w.asked === bottom && w.output !== bottom && fillsBoth(w)) result.bring = w.id;
  }
  for (const w of there) if (!guests.includes(w) && w.id !== result.bring) result.leave = w.id;
  return result;
}

// The app that the user can change this for: one that has the bottom screen now,
// or the one on the top screen if it has a second window or was changed before.
function choice(windows, guest, topWindow, uses) {
  const shown = windows.find(w => w.id === guest) ?? windows.find(w => w.id === topWindow);
  if (!shown) return "";
  return guest || shown.app in uses || windowsOf(windows, shown.app).length > 1 ? shown.app : "";
}

// The items whose name has a word that starts with the text, and then those that
// have it somewhere else.
function search(items, text, nameOf) {
  const wanted = text.trim().toLowerCase();
  if (!wanted) return items;
  const first = [], second = [];
  for (const item of items) {
    const name = nameOf(item).toLowerCase();
    if (name.startsWith(wanted) || name.includes(" " + wanted)) first.push(item);
    else if (name.includes(wanted)) second.push(item);
  }
  return first.concat(second);
}
