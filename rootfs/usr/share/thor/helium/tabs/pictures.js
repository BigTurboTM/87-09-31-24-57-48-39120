// A small picture of each tab, kept in memory only and never on the disk.
import {here} from "./both.js";

const width = 400, height = 225;
const name = id => `https://pictures/${id}`;
// Incognito's own store is in memory, and gone with its last window. The normal one's
// would be on the disk, so its pictures are in the store that both share.
const own = here === "incognito" ? caches.open("pictures") : undefined;

const toUrl = async blob => {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    return "data:image/jpeg;base64," + btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(""));
};

export async function takePicture(tab) {
    if (tab?.id === undefined || tab.discarded) return;
    try {
        const shot = await chrome.tabs.captureVisibleTab(tab.windowId, {format: "jpeg", quality: 80});
        // The picture is of whatever is in front now, which may be another tab.
        const [front] = await chrome.tabs.query({active: true, windowId: tab.windowId});
        if (front?.id !== tab.id) return;
        const full = await createImageBitmap(await (await fetch(shot)).blob());
        const scale = Math.max(width / full.width, height / full.height);
        const canvas = new OffscreenCanvas(width, height);
        const pen = canvas.getContext("2d");
        pen.imageSmoothingQuality = "high";
        pen.drawImage(full, 0, 0, full.width * scale, full.height * scale);
        const blob = await canvas.convertToBlob({type: "image/jpeg", quality: 0.8});
        if (own) await (await own).put(name(tab.id), new Response(blob));
        else await chrome.storage.session.set({[tab.id]: await toUrl(blob)});
    } catch {
        // Some pages may not be captured, and a tab can close meanwhile.
    }
}

export async function getPicture(id) {
    if (!own) return (await chrome.storage.session.get(String(id)))[id];
    const found = await (await own).match(name(id));
    return found && toUrl(await found.blob());
}

export const dropPicture = async id => own ? (await own).delete(name(id)) : chrome.storage.session.remove(String(id));
