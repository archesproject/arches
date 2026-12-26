import { onMounted, onUnmounted, shallowRef } from "vue";

import type { ShallowRef } from "vue";

const BODY = "body" as const;
const OVERLAY_HOST_CLASS = "map-component-overlay-host";

export type OverlayAppendTarget = typeof BODY | HTMLElement;

/**
 * Where a dropdown in a map panel appends its list.
 *
 * Appended to its own panel ("self"), a list near the bottom of the panel is
 * cut off by the panel's scroll area. Appended to the page body it is never
 * cut off, and OpenVue opens it upward near the bottom of the window. But the
 * body is not shown while the map is fullscreen, so then the list goes into
 * a host inside the fullscreen element.
 *
 * OpenVue places a list that is not appended to "self" in page coordinates:
 * its position on screen plus the page's scroll. The fullscreen element is
 * fixed at the top left of the screen, so the host is shifted back by the
 * page's scroll. The page cannot scroll while fullscreen, so that holds until
 * fullscreen ends.
 */
export function useOverlayAppendTarget(): Readonly<
    ShallowRef<OverlayAppendTarget>
> {
    const appendTarget = shallowRef<OverlayAppendTarget>(BODY);

    function updateAppendTarget(): void {
        const fullscreenElement = document.fullscreenElement;
        appendTarget.value =
            fullscreenElement instanceof HTMLElement
                ? findOrCreateOverlayHost(fullscreenElement)
                : BODY;
    }

    onMounted(() => {
        updateAppendTarget();
        document.addEventListener("fullscreenchange", updateAppendTarget);
    });

    onUnmounted(() => {
        document.removeEventListener("fullscreenchange", updateAppendTarget);
    });

    return appendTarget;
}

function findOrCreateOverlayHost(fullscreenElement: HTMLElement): HTMLElement {
    let host = fullscreenElement.querySelector<HTMLElement>(
        `:scope > .${OVERLAY_HOST_CLASS}`,
    );
    if (!host) {
        host = document.createElement("div");
        host.className = OVERLAY_HOST_CLASS;
        fullscreenElement.append(host);
    }
    Object.assign(host.style, {
        position: "absolute",
        top: `${-window.scrollY}px`,
        left: `${-window.scrollX}px`,
        width: "0",
        height: "0",
    });
    return host;
}
