import { defineComponent, h } from "vue";
import { afterEach, describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";

import { useOverlayAppendTarget } from "@/arches_vue_components/components/MapComponent/composables/useOverlayAppendTarget.ts";

import type { ShallowRef } from "vue";
import type { OverlayAppendTarget } from "@/arches_vue_components/components/MapComponent/composables/useOverlayAppendTarget.ts";

const HOST_SELECTOR = ":scope > .map-component-overlay-host";

function mountWithAppendTarget(): {
    appendTarget: Readonly<ShallowRef<OverlayAppendTarget>>;
    unmount: () => void;
} {
    let appendTarget!: Readonly<ShallowRef<OverlayAppendTarget>>;
    const wrapper = mount(
        defineComponent({
            setup() {
                appendTarget = useOverlayAppendTarget();
                return () => h("div");
            },
        }),
    );
    return { appendTarget, unmount: () => wrapper.unmount() };
}

function setFullscreenElement(element: Element | null): void {
    Object.defineProperty(document, "fullscreenElement", {
        configurable: true,
        get: () => element,
    });
    document.dispatchEvent(new Event("fullscreenchange"));
}

function setPageScroll(x: number, y: number): void {
    Object.defineProperty(window, "scrollX", { configurable: true, value: x });
    Object.defineProperty(window, "scrollY", { configurable: true, value: y });
}

describe("useOverlayAppendTarget", () => {
    afterEach(() => {
        setFullscreenElement(null);
        setPageScroll(0, 0);
        document.body.innerHTML = "";
    });

    it("appends to the page body when nothing is fullscreen", () => {
        const { appendTarget } = mountWithAppendTarget();

        expect(appendTarget.value).toBe("body");
    });

    it("appends to a host inside the fullscreen element", () => {
        const map = document.createElement("div");
        document.body.append(map);
        const { appendTarget } = mountWithAppendTarget();

        setFullscreenElement(map);

        const host = map.querySelector(HOST_SELECTOR);
        expect(host).not.toBeNull();
        expect(appendTarget.value).toBe(host);
    });

    it("shifts the host back by the page's scroll", () => {
        const map = document.createElement("div");
        document.body.append(map);
        setPageScroll(30, 120);
        const { appendTarget } = mountWithAppendTarget();

        setFullscreenElement(map);

        const host = appendTarget.value as HTMLElement;
        expect(host.style.position).toBe("absolute");
        expect(host.style.top).toBe("-120px");
        expect(host.style.left).toBe("-30px");
    });

    it("reuses one host each time the map goes fullscreen", () => {
        const map = document.createElement("div");
        document.body.append(map);
        mountWithAppendTarget();
        mountWithAppendTarget();

        setFullscreenElement(map);
        setFullscreenElement(null);
        setFullscreenElement(map);

        expect(map.querySelectorAll(HOST_SELECTOR)).toHaveLength(1);
    });

    it("goes back to the page body when fullscreen ends", () => {
        const map = document.createElement("div");
        document.body.append(map);
        const { appendTarget } = mountWithAppendTarget();
        setFullscreenElement(map);

        setFullscreenElement(null);

        expect(appendTarget.value).toBe("body");
    });

    it("stops following fullscreen changes once unmounted", () => {
        const map = document.createElement("div");
        document.body.append(map);
        const { appendTarget, unmount } = mountWithAppendTarget();
        unmount();

        setFullscreenElement(map);

        expect(appendTarget.value).toBe("body");
    });
});
