// Incognito tabs have a window of their own with this same grid, on the same place as
// the normal one. Each only knows its own tabs. They ask each other for the rest
// through a store in memory, which never holds anything about incognito pages.
export const here = chrome.extension.inIncognitoContext ? "incognito" : "normal";
export const there = here === "normal" ? "incognito" : "normal";
const store = chrome.storage.session;

// A new tab of the normal window is the grid. Helium doesn't allow that in incognito.
export const isGrid = tab => (here === "normal" ? /^chrome:\/\/newtab|^chrome-extension:.*\/(open|grid)\.html/ : /^chrome-extension:.*\/grid\.html/)
    .test(tab.pendingUrl || tab.url);

export const allTabs = async () => (await chrome.tabs.query({windowType: "normal"})).sort((one, two) => one.windowId - two.windowId || one.index - two.index);

export async function goTo(tab) {
    await chrome.tabs.update(tab.id, {active: true});
    await chrome.windows.update(tab.windowId, {focused: true});
}

// True once the other side has done it.
export function ask(what) {
    const id = crypto.randomUUID();
    return new Promise(resolve => {
        const end = done => {
            store.onChanged.removeListener(listen);
            clearTimeout(timer);
            resolve(done);
        };
        const listen = changes => changes.done?.newValue === id && end(true);
        const timer = setTimeout(end, 1000, false);
        store.onChanged.addListener(listen);
        store.set({ask: {to: there, what, id}});
    });
}

export const onAsk = answers => store.onChanged.addListener(async changes => {
    const {to, what, id} = changes.ask?.newValue ?? {};
    if (to !== here) return;
    await answers[what]?.();
    await store.set({done: id});
});

export async function showOther() {
    const {incognito} = await store.get("incognito");
    if ((here === "incognito" || incognito) && await ask("show")) return;
    if (here === "normal") await chrome.windows.create({incognito: true, url: "grid.html"});
}
