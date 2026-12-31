import {allTabs, goTo, here, isGrid, showOther} from "./both.js";
import {getPicture} from "./pictures.js";

const grid = document.getElementById("grid"), kinds = document.getElementById("kinds");
const add = (parent, tag, name, more = {}) =>
    parent.appendChild(Object.assign(document.createElement(tag), {className: name, ...more}));

// The worker closes this tab as soon as another one is in front.
const back = () => grid.querySelector(".current .open")?.click();

// The worker closes these in a few seconds. Until then "Undo" is in their place, so that
// the others stay where they are.
const closing = new Set();
function setClosed(tab, really) {
    really ? closing.add(tab.id) : closing.delete(tab.id);
    chrome.runtime.sendMessage({[really ? "close" : "keep"]: tab.id});
    draw();
}

async function show(tab, picture) {
    const card = add(grid, "div", "card");
    card.dataset.tab = tab.id;
    if (closing.has(tab.id)) {
        card.classList.add("closed");
        return add(card, "button", "undo", {textContent: "Undo", onclick: () => setClosed(tab, false)});
    }
    const open = add(card, "button", "open", {onclick: () => goTo(tab)});
    const title = add(open, "div", "title");
    const icon = new URL(chrome.runtime.getURL("/_favicon/"));
    if (tab.url === "chrome://newtab/") icon.pathname = "/incognito.svg";
    else icon.search = new URLSearchParams({pageUrl: tab.url || tab.pendingUrl || "", size: 64});
    add(title, "img", "", {src: icon, alt: ""});
    add(title, "span", "", {textContent: tab.title || "New tab"});
    const place = add(open, "div", "picture");
    if (picture) place.style.backgroundImage = `url(${picture})`;
    else add(place, "img", "", {src: icon, alt: ""});
    const close = add(card, "button", "close", {ariaLabel: "Close", tabIndex: -1, onclick: () => setClosed(tab, true)});
    close.innerHTML = '<svg viewBox="0 0 14 14"><path d="M3 3l8 8M11 3l-8 8"/></svg>';
}

// Tabs also change while the other kind is in front.
async function draw() {
    const tabs = (await allTabs()).filter(tab => !isGrid(tab));
    const pictures = await Promise.all(tabs.map(tab => getPicture(tab.id)));
    const cards = [...grid.children];
    // Without the card that had the focus, the next one gets it.
    const at = cards.findIndex(card => card.contains(document.activeElement));
    const focus = [...cards.slice(at), ...cards.slice(0, Math.max(at, 0)).reverse()].map(card => card.dataset.tab);
    const first = !cards.length, {scrollTop} = grid;
    grid.replaceChildren();
    tabs.forEach((tab, index) => show(tab, pictures[index]));
    const last = tabs.filter(tab => !closing.has(tab.id)).reduce((one, two) => one?.lastAccessed > two.lastAccessed ? one : two, undefined);
    const find = id => grid.querySelector(`[data-tab="${id}"]`);
    const current = last && find(last.id);
    current?.classList.add("current");
    grid.scrollTop = scrollTop;
    if (first) current?.scrollIntoView({block: "center"});
    const next = first ? current : at < 0 ? undefined : focus.map(find).find(Boolean);
    next?.querySelector(".open, .undo").focus({focusVisible: false, preventScroll: true});
}
let waiting;
const drawSoon = () => {
    clearTimeout(waiting);
    waiting = setTimeout(draw, 50);
};
await draw();
chrome.tabs.onCreated.addListener(drawSoon);
chrome.tabs.onRemoved.addListener(drawSoon);
chrome.tabs.onUpdated.addListener((id, change) => (change.title || change.favIconUrl) && drawSoon());

for (const button of document.querySelectorAll("[data-open]"))
    button.onclick = () => chrome.tabs.create({url: button.dataset.open});

// The extensions take the place of the rail that opened them.
const tools = document.getElementById("tools"), extensions = document.getElementById("extensions");
const [more, less] = [document.getElementById("more"), document.getElementById("less")];
const swap = open => {
    tools.hidden = open;
    extensions.hidden = !open;
    (open ? less : more).focus({focusVisible: false});
};
more.onclick = async () => {
    const all = await chrome.runtime.sendNativeMessage("thor.extensions", {}).catch(() => []);
    const names = Object.fromEntries((await chrome.management.getAll()).map(({id, name}) => [id, name]));
    while (less.nextSibling) less.nextSibling.remove();
    for (const extension of all) {
        if (here === "incognito" && !extension.incognito || !names[extension.id]) continue;
        const button = add(extensions, "button", "", {
            ariaLabel: names[extension.id],
            // Those that are taller than the Thor's screen open as a page. Held, it is the other way round.
            onclick: () => chrome.runtime.sendMessage({...extension, key: extension.key && !extension.tall}),
            oncontextmenu: event => {
                event.preventDefault();
                chrome.runtime.sendMessage({...extension, key: extension.key && extension.tall});
            },
        });
        add(button, "img", "", {src: `chrome://extension-icon/${extension.id}/48/1`, alt: ""});
    }
    swap(true);
};
less.onclick = () => swap(false);

// A tap on the other kind of tabs shows those, and a tap on this kind opens a new one.
const choose = kind => {
    for (const button of kinds.children) {
        const chosen = button.dataset.kind === kind;
        const words = button.dataset.kind === "normal" ? "tab" : "incognito tab";
        button.classList.toggle("chosen", chosen);
        button.ariaLabel = chosen ? `New ${words}` : `Show ${words}s`;
    }
};
choose(here);
document.documentElement.classList.add(here);
for (const button of kinds.children)
    button.onclick = async () => {
        const {kind} = button.dataset;
        if (kinds.inert) return;
        if (kind === here) return chrome.tabs.create({});
        kinds.inert = true;
        choose(kind);
        await showOther();
        // This grid is behind the other one now.
        setTimeout(() => {
            choose(here);
            kinds.inert = false;
        }, 500);
    };

// The gamepad's arrows go to the nearest button in their direction.
const ways = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
addEventListener("keydown", event => {
    if (event.key === "Delete") document.activeElement.parentElement.querySelector(".close")?.click();
    if (event.key === "Escape" || event.key === "BrowserBack") extensions.hidden ? back() : swap(false);
    const way = ways[event.key];
    if (!way) return;
    event.preventDefault();
    const middle = item => {
        const box = item.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
    };
    const from = middle(document.activeElement);
    let best, least = Infinity;
    for (const item of document.querySelectorAll(".open, .undo, nav :not([hidden]) > button")) {
        const to = middle(item);
        const along = (to[0] - from[0]) * way[0] + (to[1] - from[1]) * way[1];
        const aside = Math.abs((to[0] - from[0]) * way[1]) + Math.abs((to[1] - from[1]) * way[0]);
        // Sideways stays in the row; up and down take the next row, whatever is in it.
        const far = way[0] ? along + aside * 4 : along * 4 + aside;
        if (along > 5 && far < least) [best, least] = [item, far];
    }
    best?.focus({focusVisible: true});
    best?.scrollIntoView({block: "nearest"});
});
