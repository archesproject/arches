import type { InjectionKey, ShallowRef } from "vue";
import type { FeatureCollection } from "geojson";

import type {
    DrawMode,
    MapSettings,
} from "@/arches_vue_components/components/MapComponent/types.ts";

export const BUFFER_FILL_COLOR = "#ea7f08";
export const BUFFER_FILL_OPACITY = 0.3;
export const BUFFER_LAYER_ID = "buffer-layer";
export const DEFAULT_FEATURE_COLOR = "#c12";
export const DEFAULT_FEATURE_LINE_WIDTH = 2;
export const DEFAULT_FEATURE_POINT_FILL = "#ffffff";
export const DEFAULT_FEATURE_POINT_SIZE = 6;
export const DIRECT_SELECT = "direct_select";
export const DRAW_CREATE_EVENT = "draw.create";
export const DRAW_DELETE_EVENT = "draw.delete";
export const DRAW_LAYER_ID_PREFIX = "gl-draw-";
// Drawn geometries use the drawing library's own teal, which legends elsewhere
// name.
export const DRAW_FEATURE_COLOR = "#3bb2d0";
// Vertex and midpoint handles while a geometry is edited.
export const DRAW_HANDLE_COLOR = "#ffffff";
export const DRAW_LINE_STRING = "draw_line_string";
export const DRAW_MODE_CHANGE_EVENT = "draw.modechange";
export const DRAW_POINT = "draw_point";
export const DRAW_POLYGON = "draw_polygon";
export const DRAW_SELECTION_CHANGE_EVENT = "draw.selectionchange";
export const DRAW_UPDATE_EVENT = "draw.update";
export const EMPTY_FEATURE_COLLECTION: FeatureCollection = {
    type: "FeatureCollection",
    features: [],
};
export const FEET = "feet";
export const FIT_TO_FEATURES_MAX_ZOOM = 17;
export const FIT_TO_FEATURES_PADDING = 80;
export const FULL_TURN_DEGREES = 360;
export const GEOMETRY_TYPE_LINESTRING = "LineString";
export const GEOMETRY_TYPE_POINT = "Point";
export const GEOMETRY_TYPE_POLYGON = "Polygon";
export const KILOMETERS = "kilometers";
export const LINE = "line";
export const METERS = "meters";
export const MILES = "miles";
export const POINT = "point";
export const POLYGON = "polygon";
export const SIMPLE_SELECT = "simple_select";
export const STATIC = "static";
export const STYLE_LOAD_EVENT = "style.load";
export const YARDS = "yards";
export const BUFFER_INPUT_DEBOUNCE_MILLISECONDS = 300;
export const DEFAULT_BUFFER_DISTANCE = 100;
export const DEFAULT_OVERLAY_OPACITY_PERCENT = 100;
// Sizes another highlight around a point, such as a hovered result's ring
export const FEATURE_HIGHLIGHT_POINT_RADIUS = 11;
export const FEATURE_HIGHLIGHT_DOT_RADIUS = 5.5;
export const FEATURE_HIGHLIGHT_DOT_EDGE_WIDTH = 1.2;
export const FEATURE_HIGHLIGHT_SOURCE_ID = "map-component-feature-highlight";
export const FEATURE_HIGHLIGHT_POINT_LAYER_ID =
    "map-component-feature-highlight-point";
export const FEATURE_HIGHLIGHT_FILL_LAYER_ID =
    "map-component-feature-highlight-fill";
export const FEATURE_HIGHLIGHT_PIN_IMAGE_ID =
    "map-component-feature-highlight-pin-image";
export const FEATURE_HIGHLIGHT_OUTLINE_LAYER_ID =
    "map-component-feature-highlight-outline";
export const FEATURE_HIGHLIGHT_OUTLINE_EDGE_LAYER_ID =
    "map-component-feature-highlight-outline-edge";
// The feature chosen with "Show on map" keeps its own highlight, so a popup
// opened or closed on the map leaves it in place
export const FEATURE_FOCUS_SOURCE_ID = "map-component-feature-focus";
export const FEATURE_FOCUS_PIN_SOURCE_ID = "map-component-feature-focus-pins";
export const FEATURE_FOCUS_FILL_LAYER_ID = "map-component-feature-focus-fill";
export const FEATURE_FOCUS_OUTLINE_EDGE_LAYER_ID =
    "map-component-feature-focus-outline-edge";
export const FEATURE_FOCUS_OUTLINE_LAYER_ID =
    "map-component-feature-focus-outline";
export const FEATURE_FOCUS_POINT_LAYER_ID = "map-component-feature-focus-point";
export const FEATURE_FOCUS_PIN_LAYER_ID = "map-component-feature-focus-pin";
// A selected drawn geometry and a highlighted feature ("Show on map", a map
// popup) share one look: a magenta line with a thin dark edge. Magenta is
// rare in basemaps and stands out on dark ones; the dark edge separates it
// from light greyscale and colourful ones.
export const SELECTION_COLOR = "#d1007a";
export const SELECTION_EDGE_COLOR = "#111827";
export const SELECTION_EDGE_OPACITY = 0.9;
export const SELECTION_FILL_OPACITY = 0.18;
export const SELECTION_LINE_WIDTH = 2.5;
export const SELECTION_EDGE_WIDTH = 4;
// Kept for code that sized its own map highlights from these, such as a
// hovered result's ring.
export const FEATURE_HIGHLIGHT_COLOR = SELECTION_COLOR;
export const FEATURE_HIGHLIGHT_LINE_WIDTH = 4;
export const COORDINATE_PREVIEW_SOURCE_ID = "map-component-coordinate-preview";
export const COMPONENT_LAYER_ID_PREFIX = "map-component-";
export const WGS84_SRID = "4326";
export const EXPAND_MAP_ACTION_ID = "expand-map";

export const DRAW_MODE_BY_GEOMETRY_TYPE: Record<string, DrawMode> = {
    [GEOMETRY_TYPE_POINT]: POINT,
    [GEOMETRY_TYPE_LINESTRING]: LINE,
    [GEOMETRY_TYPE_POLYGON]: POLYGON,
};

export const GEOMETRY_ICON_BY_TYPE: Record<string, string> = {
    Point: "pi pi-map-marker",
    MultiPoint: "pi pi-map-marker",
    LineString: "pi pi-minus",
    MultiLineString: "pi pi-minus",
    Polygon: "pi pi-stop",
    MultiPolygon: "pi pi-stop",
};

export const DEFAULT_MAP_SETTINGS: MapSettings = {
    showCursorCoordinates: true,
    coordinateReadoutSrid: WGS84_SRID,
    coordinateReadoutFormat: "dd",
    showMapScale: true,
    mapScaleUnit: "metric",
    showZoomLevel: true,
    geocoderVisible: true,
    showNavigationControl: true,
    showFullscreenControl: true,
    scrollZoomRequiresKey: false,
    allow3d: false,
};

export const panelHeaderActionsKey: InjectionKey<
    Readonly<ShallowRef<HTMLDivElement | null>>
> = Symbol("panelHeaderActions");

export const mapExpandTargetKey: InjectionKey<
    Readonly<ShallowRef<HTMLElement | null>>
> = Symbol("mapExpandTarget");
