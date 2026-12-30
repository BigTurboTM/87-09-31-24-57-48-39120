import {takePicture} from "./pictures.js";

const grid = document.getElementById("grid");
const add = (parent, tag, name, more = {}) =>
    parent.appendChild(Object.assign(document.createElement(tag), {className: name, ...more}));

// As large as the window allows, whose width may include 40 for a shadow.
// Helium's own limit is 800 by 600.
const {width, height} = await chrome.windows.getCurrent();
document.body.style.width = `${Math.min(780, width - 90)}px`;
document.body.style.maxHeight = `${Math.min(590, height - 56)}px`;

const tabs = await chrome.tabs.query({currentWindow: true});
const pictures = await chrome.storage.session.get(tabs.map(tab => String(tab.id)));

function show(tab) {
    const card = add(grid, "div", tab.active ? "card current" : "card");
    const open = add(card, "button", "open");
    const title = add(open, "div", "title");
    const icon = new URL(chrome.runtime.getURL("/_favicon/"));
    icon.search = new URLSearchParams({pageUrl: tab.url || tab.pendingUrl || "", size: 32});
    add(title, "img", "", {src: icon, alt: ""});
    add(title, "span", "", {textContent: tab.title || "New tab"});
    const picture = add(open, "div", "picture");
    const set = data => { if (data) picture.style.backgroundImage = `url(${data})`; };
    set(pictures[tab.id]);
    if (tab.active) takePicture(tab).then(set);
    open.onclick = async () => {
        await chrome.tabs.update(tab.id, {active: true});
        window.close();
    };
    const close = add(card, "button", "close", {ariaLabel: "Close", tabIndex: -1});
    close.innerHTML = '<svg viewBox="0 0 14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M3 3l8 8M11 3l-8 8"/></svg>';
    close.onclick = async () => {
        // The window would go with its last tab.
        const last = grid.querySelectorAll(".card").length === 1;
        if (last) await chrome.tabs.create({});
        await chrome.tabs.remove(tab.id);
        if (last) return window.close();
        const next = (card.nextElementSibling ?? card.previousElementSibling).querySelector(".open");
        card.remove();
        next.focus();
        const [front] = await chrome.tabs.query({currentWindow: true, active: true});
        for (const other of grid.querySelectorAll(".card"))
            other.classList.toggle("current", other.tab === front?.id);
    };
    card.tab = tab.id;
    return open;
}

let current;
for (const tab of tabs) {
    const open = show(tab);
    if (tab.active) current = open;
}
current?.focus({focusVisible: false});
current?.scrollIntoView({block: "center"});

for (const button of document.querySelectorAll("nav button"))
    button.onclick = async () => {
        if (button.dataset.open === "private") await chrome.windows.create({incognito: true});
        else if (button.dataset.open === "reload") await chrome.tabs.reload();
        else await chrome.tabs.create(button.dataset.open ? {url: button.dataset.open} : {});
        window.close();
    };

// The gamepad's arrows go to the nearest button in their direction.
const ways = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
addEventListener("keydown", event => {
    if (event.key === "Delete") document.activeElement.parentElement.querySelector(".close")?.click();
    const way = ways[event.key];
    if (!way) return;
    event.preventDefault();
    const middle = item => {
        const box = item.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
    };
    const from = middle(document.activeElement);
    let best, least = Infinity;
    for (const item of document.querySelectorAll(".open, nav button")) {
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
