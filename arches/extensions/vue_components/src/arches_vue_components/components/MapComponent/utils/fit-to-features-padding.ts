import { FIT_TO_FEATURES_PADDING } from "@/arches_vue_components/components/MapComponent/constants.ts";

import type { PaddingOptions } from "maplibre-gl";

export function getFitToFeaturesPadding(
    mapRect: DOMRect,
    floatingPanelRect?: DOMRect,
): PaddingOptions {
    const padding = {
        top: FIT_TO_FEATURES_PADDING,
        right: FIT_TO_FEATURES_PADDING,
        bottom: FIT_TO_FEATURES_PADDING,
        left: FIT_TO_FEATURES_PADDING,
    };
    if (!floatingPanelRect) {
        return padding;
    }

    const coveredFromLeft = floatingPanelRect.right - mapRect.left;
    const coveredFromRight = mapRect.right - floatingPanelRect.left;
    const coveredWidth = Math.min(coveredFromLeft, coveredFromRight);
    const widthLeftToFit =
        mapRect.width - coveredWidth - 2 * FIT_TO_FEATURES_PADDING;
    if (widthLeftToFit <= 0) {
        return padding;
    }

    if (coveredFromLeft <= coveredFromRight) {
        padding.left += coveredWidth;
    } else {
        padding.right += coveredWidth;
    }
    return padding;
}
