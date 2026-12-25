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
// cover their screen. "uses" says for each app whether the user gave it the
// bottom screen (true) or kept the keyboard there (false). "accepted" has the
// windows that got the screen before.
//
// Returns the ids of the window that the bottom screen belongs to, of one that
// should be brought there, and of one that has to leave. "lone" is set if that
// one covers the screen like the second window of an app whose first is missing.
function decide(windows, bottom, uses, accepted) {
  const result = { guest: 0, bring: 0, leave: 0, lone: false };
  for (const w of windows) {
    if (uses[w.app] !== true || accepted.includes(w.id)) continue;
    if (windowsOf(windows, w.app)[1]?.id === w.id) result.bring = w.id;
  }
  for (const w of windows.filter(w => w.output === bottom).sort((a, b) => b.id - a.id)) {
    const partner = windowsOf(windows, w.app).some(other => other.id !== w.id && other.output !== bottom);
    if (uses[w.app] !== false && (accepted.includes(w.id) || w.full && partner)) {
      result.guest = result.guest || w.id;
    } else if (w.id !== result.bring) {
      result.leave = w.id;
      result.lone = w.full && uses[w.app] !== false && !partner;
    }
  }
  return result;
}

// The app that the user can change this for: one that has the bottom screen now,
// or the one on the top screen if it has a second window or was changed before.
function choice(windows, guest, topWindow, uses) {
  const shown = windows.find(w => w.id === guest) ?? windows.find(w => w.id === topWindow);
  if (!shown) return "";
  return guest || shown.app in uses || windowsOf(windows, shown.app).length > 1 ? shown.app : "";
}
