// A small picture of each tab, kept in memory only and never on the disk.
const width = 400, height = 225;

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
        const bytes = new Uint8Array(await (await canvas.convertToBlob({type: "image/jpeg", quality: 0.8})).arrayBuffer());
        const picture = "data:image/jpeg;base64," + btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(""));
        await chrome.storage.session.set({[tab.id]: picture});
        return picture;
    } catch {
        // Some pages may not be captured, and a tab can close meanwhile.
    }
}
