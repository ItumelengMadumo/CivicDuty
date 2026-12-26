/** A link to a page of this app, to share with someone. */
export function appLink(path: string): string {
    return new URL(path, document.baseURI).href;
}

export async function copyLink(path: string): Promise<boolean> {
    try {
        await navigator.clipboard.writeText(appLink(path));
        return true;
    } catch {
        return false; // Not allowed, or not a secure page. The link is on screen to copy by hand
    }
}
