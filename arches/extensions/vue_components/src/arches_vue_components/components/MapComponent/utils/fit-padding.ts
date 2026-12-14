import type { PaddingOptions } from "maplibre-gl";

export type ScreenRect = Pick<DOMRect, "top" | "right" | "bottom" | "left">;

/**
 * Padding for fitBounds that keeps features out from under an element
 * floating over one side of the map, such as an open tool panel.
 *
 * The obstruction is treated as covering whichever side of the map it is
 * nearer to. It is ignored when it doesn't overlap the map, or when padding
 * around it would leave less than minFitWidth pixels to fit features into.
 */
export function fitPaddingAroundObstruction(
    containerRect: ScreenRect,
    obstructionRect: ScreenRect | null,
    basePadding: number,
    minFitWidth: number,
): PaddingOptions {
    const padding: PaddingOptions = {
        top: basePadding,
        right: basePadding,
        bottom: basePadding,
        left: basePadding,
    };
    if (obstructionRect === null) {
        return padding;
    }

    const overlapsVertically =
        obstructionRect.bottom > containerRect.top &&
        obstructionRect.top < containerRect.bottom;
    if (!overlapsVertically) {
        return padding;
    }

    const containerWidth = containerRect.right - containerRect.left;
    const gapOnLeft = obstructionRect.left - containerRect.left;
    const gapOnRight = containerRect.right - obstructionRect.right;
    const coversLeftSide = gapOnLeft <= gapOnRight;
    const coveredWidth = coversLeftSide
        ? obstructionRect.right - containerRect.left
        : containerRect.right - obstructionRect.left;
    if (coveredWidth <= 0) {
        return padding;
    }

    const widthLeftToFit = containerWidth - coveredWidth - 2 * basePadding;
    if (widthLeftToFit < minFitWidth) {
        return padding;
    }

    if (coversLeftSide) {
        padding.left = coveredWidth + basePadding;
    } else {
        padding.right = coveredWidth + basePadding;
    }
    return padding;
}
