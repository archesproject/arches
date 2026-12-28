import {
    DRAW_FEATURE_COLOR,
    DRAW_HANDLE_COLOR,
    SELECTION_COLOR,
    SELECTION_EDGE_COLOR,
    SELECTION_EDGE_OPACITY,
    SELECTION_EDGE_WIDTH,
    SELECTION_LINE_WIDTH,
} from "@/arches_vue_components/components/MapComponent/constants.ts";

// A style layer as @mapbox/mapbox-gl-draw takes it: it supplies the source
// and adds ".cold"/".hot" to each id. Ids must keep the "gl-draw-" prefix,
// which the map uses to tell drawn geometries from overlays.
export interface DrawStyleLayer {
    id: string;
    type: "fill" | "line" | "circle";
    filter: unknown[];
    layout?: Record<string, unknown>;
    paint: Record<string, unknown>;
}

const IS_POLYGON = ["==", "$type", "Polygon"];
const IS_LINE_OR_POLYGON = [
    "any",
    ["==", "$type", "LineString"],
    ["==", "$type", "Polygon"],
];
const IS_POINT = ["==", "$type", "Point"];
const IS_SELECTED = ["==", "active", "true"];
const IS_SELECTED_EXPRESSION = ["==", ["get", "active"], "true"];
const ROUND_LINE_LAYOUT = { "line-cap": "round", "line-join": "round" };

function whenSelected(selected: unknown, otherwise: unknown): unknown[] {
    return ["case", IS_SELECTED_EXPRESSION, selected, otherwise];
}

/**
 * The drawing library's default theme with a selected (active) geometry in
 * the map's selection style (see SELECTION_COLOR) instead of orange, which is
 * close to the roads and land colours of most basemaps. A selected point is a
 * magenta dot with the same dark edge. Vertex and midpoint handles stay white
 * so they read as handles, and unselected geometries keep the library's teal.
 */
export const DRAW_STYLES: DrawStyleLayer[] = [
    {
        id: "gl-draw-polygon-fill",
        type: "fill",
        filter: ["all", IS_POLYGON],
        paint: {
            "fill-color": whenSelected(SELECTION_COLOR, DRAW_FEATURE_COLOR),
            "fill-opacity": whenSelected(0.15, 0.1),
        },
    },
    {
        id: "gl-draw-lines-selected-edge",
        type: "line",
        filter: ["all", IS_LINE_OR_POLYGON, IS_SELECTED],
        layout: ROUND_LINE_LAYOUT,
        paint: {
            "line-color": SELECTION_EDGE_COLOR,
            "line-opacity": SELECTION_EDGE_OPACITY,
            "line-width": SELECTION_EDGE_WIDTH,
        },
    },
    {
        id: "gl-draw-lines",
        type: "line",
        filter: IS_LINE_OR_POLYGON,
        layout: ROUND_LINE_LAYOUT,
        paint: {
            "line-color": whenSelected(SELECTION_COLOR, DRAW_FEATURE_COLOR),
            "line-width": whenSelected(SELECTION_LINE_WIDTH, 2),
        },
    },
    {
        id: "gl-draw-point-outer",
        type: "circle",
        filter: ["all", IS_POINT, ["==", "meta", "feature"]],
        paint: {
            "circle-radius": whenSelected(7, 5),
            "circle-color": whenSelected(
                SELECTION_EDGE_COLOR,
                DRAW_HANDLE_COLOR,
            ),
            "circle-opacity": whenSelected(SELECTION_EDGE_OPACITY, 1),
        },
    },
    {
        id: "gl-draw-point-inner",
        type: "circle",
        filter: ["all", IS_POINT, ["==", "meta", "feature"]],
        paint: {
            "circle-radius": whenSelected(6, 3),
            "circle-color": whenSelected(SELECTION_COLOR, DRAW_FEATURE_COLOR),
        },
    },
    {
        id: "gl-draw-vertex-outer",
        type: "circle",
        filter: [
            "all",
            IS_POINT,
            ["==", "meta", "vertex"],
            ["!=", "mode", "simple_select"],
        ],
        paint: {
            "circle-radius": whenSelected(7, 5),
            "circle-color": DRAW_HANDLE_COLOR,
            "circle-stroke-color": SELECTION_EDGE_COLOR,
            "circle-stroke-opacity": SELECTION_EDGE_OPACITY,
            "circle-stroke-width": 1,
        },
    },
    {
        id: "gl-draw-vertex-inner",
        type: "circle",
        filter: [
            "all",
            IS_POINT,
            ["==", "meta", "vertex"],
            ["!=", "mode", "simple_select"],
        ],
        paint: {
            "circle-radius": whenSelected(5, 3),
            "circle-color": SELECTION_COLOR,
        },
    },
    {
        id: "gl-draw-midpoint",
        type: "circle",
        filter: ["all", ["==", "meta", "midpoint"]],
        paint: {
            "circle-radius": 3.5,
            "circle-color": SELECTION_COLOR,
            "circle-stroke-color": DRAW_HANDLE_COLOR,
            "circle-stroke-width": 1,
        },
    },
];
