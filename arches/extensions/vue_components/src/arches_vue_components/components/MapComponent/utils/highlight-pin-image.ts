import {
    SELECTION_COLOR,
    SELECTION_EDGE_COLOR,
} from "@/arches_vue_components/components/MapComponent/constants.ts";

// The pin, in CSS pixels: a 24 px wide head over a point whose tip is at
// PIN_TIP_Y, with a soft shadow under the tip. The image is a little taller
// than the tip so the shadow fits.
export const PIN_IMAGE_WIDTH = 28;
export const PIN_IMAGE_HEIGHT = 40;
export const PIN_TIP_Y = 36;
const PIN_PATH =
    "M0 0 C-3 -9 -12 -14 -12 -23 A12 12 0 1 1 12 -23 C12 -14 3 -9 0 0 Z";
const PIN_HEAD_CENTRE_Y = -23;
const PIN_DOT_RADIUS = 4.5;
const PIN_EDGE_WIDTH = 1.3;
const SHADOW_RADIUS_X = 7;
const SHADOW_RADIUS_Y = 2.4;
const SHADOW_COLOR = "rgba(0, 0, 0, 0.3)";
const DOT_COLOR = "#ffffff";

/**
 * Draws the highlight pin for the map at the screen's pixel ratio, so it is
 * sharp. Null where there is no canvas to draw on (tests).
 */
export function createHighlightPinImage(pixelRatio: number): ImageData | null {
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(PIN_IMAGE_WIDTH * pixelRatio);
    canvas.height = Math.ceil(PIN_IMAGE_HEIGHT * pixelRatio);
    let context: CanvasRenderingContext2D | null;
    try {
        context = canvas.getContext("2d");
    } catch {
        return null;
    }
    if (!context || typeof Path2D === "undefined") {
        return null;
    }

    context.scale(pixelRatio, pixelRatio);
    context.translate(PIN_IMAGE_WIDTH / 2, PIN_TIP_Y);

    context.fillStyle = SHADOW_COLOR;
    context.beginPath();
    context.ellipse(0, 0, SHADOW_RADIUS_X, SHADOW_RADIUS_Y, 0, 0, Math.PI * 2);
    context.fill();

    const pin = new Path2D(PIN_PATH);
    context.fillStyle = SELECTION_COLOR;
    context.fill(pin);
    context.lineWidth = PIN_EDGE_WIDTH;
    context.strokeStyle = SELECTION_EDGE_COLOR;
    context.stroke(pin);

    context.fillStyle = DOT_COLOR;
    context.beginPath();
    context.arc(0, PIN_HEAD_CENTRE_Y, PIN_DOT_RADIUS, 0, Math.PI * 2);
    context.fill();

    return context.getImageData(0, 0, canvas.width, canvas.height);
}
