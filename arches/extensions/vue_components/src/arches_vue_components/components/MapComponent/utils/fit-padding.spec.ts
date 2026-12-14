import { describe, expect, it } from "vitest";

import { fitPaddingAroundObstruction } from "@/arches_vue_components/components/MapComponent/utils/fit-padding.ts";

const BASE_PADDING = 80;
const MIN_FIT_WIDTH = 160;
const CONTAINER = { top: 100, right: 1100, bottom: 700, left: 100 };

describe("fitPaddingAroundObstruction", () => {
    it("uses the base padding on every side without an obstruction", () => {
        expect(
            fitPaddingAroundObstruction(
                CONTAINER,
                null,
                BASE_PADDING,
                MIN_FIT_WIDTH,
            ),
        ).toEqual({ top: 80, right: 80, bottom: 80, left: 80 });
    });

    it("pads the left side past a panel floating on the left", () => {
        const panel = { top: 110, right: 460, bottom: 600, left: 110 };

        expect(
            fitPaddingAroundObstruction(
                CONTAINER,
                panel,
                BASE_PADDING,
                MIN_FIT_WIDTH,
            ),
        ).toEqual({ top: 80, right: 80, bottom: 80, left: 360 + 80 });
    });

    it("pads the right side past a panel floating on the right", () => {
        const panel = { top: 110, right: 1090, bottom: 600, left: 790 };

        expect(
            fitPaddingAroundObstruction(
                CONTAINER,
                panel,
                BASE_PADDING,
                MIN_FIT_WIDTH,
            ),
        ).toEqual({ top: 80, right: 310 + 80, bottom: 80, left: 80 });
    });

    it("ignores a panel that doesn't overlap the map vertically", () => {
        const panel = { top: 800, right: 460, bottom: 900, left: 110 };

        expect(
            fitPaddingAroundObstruction(
                CONTAINER,
                panel,
                BASE_PADDING,
                MIN_FIT_WIDTH,
            ),
        ).toEqual({ top: 80, right: 80, bottom: 80, left: 80 });
    });

    it("ignores a panel when too little width would be left to fit into", () => {
        const narrowContainer = {
            top: 100,
            right: 600,
            bottom: 700,
            left: 100,
        };
        const panel = { top: 110, right: 460, bottom: 600, left: 110 };

        expect(
            fitPaddingAroundObstruction(
                narrowContainer,
                panel,
                BASE_PADDING,
                MIN_FIT_WIDTH,
            ),
        ).toEqual({ top: 80, right: 80, bottom: 80, left: 80 });
    });
});
