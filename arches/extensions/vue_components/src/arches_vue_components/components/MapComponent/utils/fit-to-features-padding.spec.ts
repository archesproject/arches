import { describe, expect, it } from "vitest";

import { FIT_TO_FEATURES_PADDING } from "@/arches_vue_components/components/MapComponent/constants.ts";
import { getFitToFeaturesPadding } from "@/arches_vue_components/components/MapComponent/utils/fit-to-features-padding.ts";

const EVEN_PADDING = {
    top: FIT_TO_FEATURES_PADDING,
    right: FIT_TO_FEATURES_PADDING,
    bottom: FIT_TO_FEATURES_PADDING,
    left: FIT_TO_FEATURES_PADDING,
};
const MAP_RECT = new DOMRect(100, 100, 1000, 600);

describe("getFitToFeaturesPadding", () => {
    it("pads evenly without a floating panel", () => {
        expect(getFitToFeaturesPadding(MAP_RECT)).toEqual(EVEN_PADDING);
    });

    it("pads past a floating panel on the left", () => {
        const floatingPanelRect = new DOMRect(110, 110, 350, 490);

        expect(getFitToFeaturesPadding(MAP_RECT, floatingPanelRect)).toEqual({
            ...EVEN_PADDING,
            left: 360 + FIT_TO_FEATURES_PADDING,
        });
    });

    it("pads past a floating panel on the right", () => {
        const floatingPanelRect = new DOMRect(740, 110, 350, 490);

        expect(getFitToFeaturesPadding(MAP_RECT, floatingPanelRect)).toEqual({
            ...EVEN_PADDING,
            right: 360 + FIT_TO_FEATURES_PADDING,
        });
    });

    it("pads evenly when no width is left beside the floating panel", () => {
        const narrowMapRect = new DOMRect(100, 100, 500, 600);
        const floatingPanelRect = new DOMRect(110, 110, 350, 490);

        expect(
            getFitToFeaturesPadding(narrowMapRect, floatingPanelRect),
        ).toEqual(EVEN_PADDING);
    });
});
