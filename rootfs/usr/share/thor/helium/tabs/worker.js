import {allTabs, ask, goTo, here, isGrid, onAsk} from "./both.js";
import {dropPicture, takePicture} from "./pictures.js";

// After an update of ours, the one from before would stay for as long as a grid is open.
addEventListener("install", () => skipWaiting());

const store = chrome.storage.session;
store.setAccessLevel({accessLevel: "TRUSTED_CONTEXTS"});
const windows = () => chrome.windows.getAll({windowTypes: ["normal"]});

// The grid is a tab too, which is gone once another one is in front.
async function openGrid(tab) {
    await takePicture(tab);
    await chrome.tabs.create({url: here === "normal" ? "open.html" : "grid.html", index: tab.index + 1, windowId: tab.windowId});
}

// Tabs that were closed in the grid, which can still take that back. They close for real a
// few seconds after the last one, or as soon as the grid is gone.
const closing = new Set();
let closingSoon;
async function closeThem() {
    clearTimeout(closingSoon);
    const ids = [...closing];
    closing.clear();
    await Promise.all(ids.map(id => chrome.tabs.remove(id).catch(() => {})));
}

const lastTabs = async () => (await allTabs()).filter(tab => !isGrid(tab) && !closing.has(tab.id)).sort((one, two) => two.lastAccessed - one.lastAccessed);

// The button opens the grid, and goes back to the last tab from there.
async function press() {
    const [tab] = await chrome.tabs.query({active: true, lastFocusedWindow: true});
    if (!tab) return;
    if (!isGrid(tab)) return openGrid(tab);
    const [last] = await lastTabs();
    if (last) await goTo(last);
}
chrome.action.onClicked.addListener(press);

// Helium's settings make this page the home page, so its home button is the button for
// the tabs. An answer without content leaves the page in front as it is.
addEventListener("fetch", event => {
    if (new URL(event.request.url).pathname !== "/button") return;
    event.respondWith(new Response(null, {status: 204, headers: {"Content-Type": "text/html"}}));
    event.waitUntil(press());
});

async function closeAll() {
    await store.remove("incognito");
    for (const {id} of await chrome.windows.getAll()) await chrome.windows.remove(id);
}

onAsk({
    async show() {
        const tabs = (await allTabs()).filter(tab => tab.active).sort((one, two) => two.lastAccessed - one.lastAccessed);
        if (!tabs.length) return chrome.windows.create(here === "normal" ? {} : {incognito: true, url: "grid.html"});
        const front = tabs.find(isGrid) ?? tabs[0];
        if (!isGrid(front)) await openGrid(front);
        await chrome.windows.update(front.windowId, {focused: true});
    },
    // Without tabs, an incognito window is only there while the grid is open.
    async tidy() {
        if ((await allTabs()).every(tab => isGrid(tab) || closing.has(tab.id))) await closeAll();
    },
    quit: closeAll,
});

// Another extension only opens what its button would show for its shortcut, which our
// program presses. It is about the page in front, so that has to be back first.
chrome.runtime.onMessage.addListener(({id, key, page, close, keep}) => {
    if (close || keep) {
        if (close) closing.add(close);
        else closing.delete(keep);
        clearTimeout(closingSoon);
        closingSoon = setTimeout(closeThem, 4000);
        return;
    }
    (async () => {
        if (!key) return chrome.tabs.create({url: page ? `chrome-extension://${id}/${page.replace(/^\//, "")}` : `chrome://extensions/?id=${id}`});
        const [last] = await lastTabs();
        if (last) await goTo(last);
        await new Promise(resolve => setTimeout(resolve, 200));
        await chrome.runtime.sendNativeMessage("thor.extensions", {press: id});
    })();
});

const askIncognito = async what => (await store.get("incognito")).incognito && ask(what);

chrome.tabs.onActivated.addListener(async ({tabId, windowId}) => {
    const tabs = await chrome.tabs.query({windowId});
    const front = tabs.find(tab => tab.id === tabId);
    await chrome.tabs.remove(tabs.filter(tab => tab !== front && isGrid(tab)).map(tab => tab.id));
    await closeThem();
    if (here === "normal" && front && !isGrid(front)) await askIncognito("tidy");
});
chrome.windows.onRemoved.addListener(async () => {
    if ((await windows()).length) return;
    // To the user it is one window, so its incognito tabs close with it.
    if (here === "normal") await askIncognito("quit");
});
if (here === "incognito") store.set({incognito: true});
// Incognito ends too soon to say so when its window is closed. The normal one gets the focus then.
else chrome.windows.onFocusChanged.addListener(async id => {
    if (id !== chrome.windows.WINDOW_ID_NONE && await askIncognito("answer") === false) await store.remove("incognito");
});

chrome.tabs.onUpdated.addListener((id, change, tab) => {
    if (change.status === "complete" && tab.active && !isGrid(tab)) setTimeout(takePicture, 500, tab);
});
chrome.tabs.onRemoved.addListener(id => dropPicture(id));
