import { computed, ref, shallowRef, watch } from "vue";

import * as maplibregl from "maplibre-gl";

import { uniqBy } from "es-toolkit";

import {
    FEATURE_FOCUS_FILL_LAYER_ID,
    FEATURE_FOCUS_OUTLINE_EDGE_LAYER_ID,
    FEATURE_FOCUS_OUTLINE_LAYER_ID,
    FEATURE_FOCUS_PIN_LAYER_ID,
    FEATURE_FOCUS_PIN_SOURCE_ID,
    FEATURE_FOCUS_POINT_LAYER_ID,
    FEATURE_FOCUS_SOURCE_ID,
    FEATURE_HIGHLIGHT_DOT_EDGE_WIDTH,
    FEATURE_HIGHLIGHT_DOT_RADIUS,
    FEATURE_HIGHLIGHT_FILL_LAYER_ID,
    FEATURE_HIGHLIGHT_OUTLINE_EDGE_LAYER_ID,
    FEATURE_HIGHLIGHT_OUTLINE_LAYER_ID,
    FEATURE_HIGHLIGHT_PIN_IMAGE_ID,
    FEATURE_HIGHLIGHT_POINT_LAYER_ID,
    FEATURE_HIGHLIGHT_SOURCE_ID,
    SELECTION_COLOR,
    SELECTION_EDGE_COLOR,
    SELECTION_EDGE_OPACITY,
    SELECTION_EDGE_WIDTH,
    SELECTION_FILL_OPACITY,
    SELECTION_LINE_WIDTH,
} from "@/arches_vue_components/components/MapComponent/constants.ts";
import { fetchClusterResourceIds } from "@/arches_vue_components/components/MapComponent/api.ts";
import { geometriesToFeatureCollection } from "@/arches_vue_components/components/MapComponent/utils/feature-collection.ts";
import {
    createHighlightPinImage,
    PIN_IMAGE_HEIGHT,
    PIN_TIP_Y,
} from "@/arches_vue_components/components/MapComponent/utils/highlight-pin-image.ts";
import { getHighlightPinPositions } from "@/arches_vue_components/components/MapComponent/utils/highlight-pins.ts";

import type { ComputedRef, Ref, ShallowRef } from "vue";
import type { Feature, Geometry } from "geojson";
import type {
    ExpressionSpecification,
    GeoJSONSource,
    LayerSpecification,
    LngLat,
    Map as MaplibreMap,
    MapGeoJSONFeature,
    MapMouseEvent,
    Popup,
} from "maplibre-gl";

import type { MapContext } from "@/arches_vue_components/components/MapComponent/types.ts";

const POINT_GEOMETRY_TYPES = ["Point", "MultiPoint"];
const POLYGON_GEOMETRY_TYPES = ["Polygon", "MultiPolygon"];

interface Highlight {
    sourceId: string;
    fillLayerId: string;
    outlineEdgeLayerId: string;
    outlineLayerId: string;
    pointLayerId: string;
    lineWidth: number;
    edgeWidth: number;
    // A pin marks the feature however small it is at the current zoom
    pin: { sourceId: string; layerId: string } | null;
}

// What a popup shows, or a map tool points at. No pin: the popup's tip
// already points at it.
const POPUP_HIGHLIGHT: Highlight = {
    sourceId: FEATURE_HIGHLIGHT_SOURCE_ID,
    fillLayerId: FEATURE_HIGHLIGHT_FILL_LAYER_ID,
    outlineEdgeLayerId: FEATURE_HIGHLIGHT_OUTLINE_EDGE_LAYER_ID,
    outlineLayerId: FEATURE_HIGHLIGHT_OUTLINE_LAYER_ID,
    pointLayerId: FEATURE_HIGHLIGHT_POINT_LAYER_ID,
    lineWidth: SELECTION_LINE_WIDTH,
    edgeWidth: SELECTION_EDGE_WIDTH,
    pin: null,
};

// The feature a page asked to show, such as with "Show on map": kept until
// the page clears it, whatever popups open and close over it
const FOCUS_HIGHLIGHT: Highlight = {
    sourceId: FEATURE_FOCUS_SOURCE_ID,
    fillLayerId: FEATURE_FOCUS_FILL_LAYER_ID,
    outlineEdgeLayerId: FEATURE_FOCUS_OUTLINE_EDGE_LAYER_ID,
    outlineLayerId: FEATURE_FOCUS_OUTLINE_LAYER_ID,
    pointLayerId: FEATURE_FOCUS_POINT_LAYER_ID,
    lineWidth: SELECTION_LINE_WIDTH,
    edgeWidth: SELECTION_EDGE_WIDTH,
    pin: {
        sourceId: FEATURE_FOCUS_PIN_SOURCE_ID,
        layerId: FEATURE_FOCUS_PIN_LAYER_ID,
    },
};

// Drawn bottom to top, so a popup's feature shows over the focused one
const HIGHLIGHTS_IN_DRAW_ORDER = [FOCUS_HIGHLIGHT, POPUP_HIGHLIGHT];

export interface UseFeaturePopupReturn
    extends Pick<
        MapContext,
        | "showFeatureHighlight"
        | "clearFeatureHighlight"
        | "showFocusedFeature"
        | "clearFocusedFeature"
        | "closeFeaturePopup"
        | "popupFeature"
    > {
    popupFeatures: ShallowRef<Feature[]>;
    popupFeatureIndex: Ref<number>;
    popupContainer: Ref<HTMLElement | null>;
    isClickableOverlayFeatureAt: (point: MapMouseEvent["point"]) => boolean;
}

export function useFeaturePopup(
    map: ShallowRef<MaplibreMap | null>,
    overlayLayerIds: ComputedRef<string[]>,
    isActivelyDrawingOrEditing: () => boolean,
    isFeatureClickBlockedByDrawing: (point: MapMouseEvent["point"]) => boolean,
    deselectDrawnFeatureIfSelected: () => void,
): UseFeaturePopupReturn {
    const popupFeatures = shallowRef<Feature[]>([]);
    const popupFeatureIndex = ref(0);
    const popupContainer = ref<HTMLElement | null>(null);
    const popupFeature = computed(
        () => popupFeatures.value[popupFeatureIndex.value] ?? null,
    );

    let activePopup: Popup | null = null;
    let latestClickToken = 0;

    watch(
        map,
        (createdMap) => {
            if (!createdMap) {
                return;
            }

            createdMap.on("click", handleMapClick);
            createdMap.on("mousemove", handleMapMousemove);
        },
        { once: true },
    );

    function handleMapClick(event: MapMouseEvent): void {
        latestClickToken += 1;

        if (!overlayLayerIds.value.length) {
            return;
        }

        const features = map.value!.queryRenderedFeatures(event.point, {
            layers: overlayLayerIds.value,
        });

        if (!features.length) {
            return;
        }
        if (isFeatureClickBlockedByDrawing(event.point)) {
            return;
        }

        if (isClusterFeature(features[0])) {
            openClusterPopup(features[0], event.lngLat);
            return;
        }

        const resourceFeatures = getResourceFeatures(features);
        if (resourceFeatures.length) {
            openFeaturePopup(resourceFeatures, event.lngLat);
        }
    }

    function isClusterFeature(feature: MapGeoJSONFeature): boolean {
        return feature.properties.total > 1;
    }

    async function openClusterPopup(
        clusterFeature: MapGeoJSONFeature,
        lngLat: LngLat,
    ): Promise<void> {
        const clickToken = latestClickToken;

        try {
            const resourceIds = await fetchClusterResourceIds(
                clusterFeature.sourceLayer!,
                clusterFeature.properties.extent,
            );
            if (clickToken !== latestClickToken || !resourceIds.length) {
                return;
            }

            openFeaturePopup(
                resourceIds.map((resourceId) => ({
                    type: "Feature",
                    properties: { resourceinstanceid: resourceId },
                    geometry: clusterFeature.geometry,
                })),
                lngLat,
            );
        } catch (error) {
            console.error("Error fetching cluster resources:", error);
        }
    }

    function getResourceFeatures(
        features: MapGeoJSONFeature[],
    ): MapGeoJSONFeature[] {
        const resourceFeatures = features.filter(
            (feature) => feature.properties.resourceinstanceid,
        );

        return uniqBy(
            resourceFeatures,
            (feature) => feature.properties.resourceinstanceid,
        );
    }

    function openFeaturePopup(features: Feature[], lngLat: LngLat): void {
        activePopup?.remove();
        deselectDrawnFeatureIfSelected();

        const container = document.createElement("div");
        container.className = "feature-info-popup-container";

        activePopup = new maplibregl.Popup({
            maxWidth: "none",
            className: "feature-info-popup",
            closeButton: false,
        })
            .setDOMContent(container)
            .setLngLat(lngLat)
            .addTo(map.value!);

        popupContainer.value = container;
        popupFeatureIndex.value = 0;
        popupFeatures.value = features;

        activePopup.on("close", () => {
            popupContainer.value = null;
            popupFeatures.value = [];
            activePopup = null;
            clearFeatureHighlight();
        });
    }

    function closeFeaturePopup(): void {
        activePopup?.remove();
    }

    function handleMapMousemove(event: MapMouseEvent): void {
        if (isActivelyDrawingOrEditing()) {
            return;
        }

        const canvas = map.value!.getCanvas();
        const isOverClickableFeature = isClickableOverlayFeatureAt(event.point);

        canvas.style.cursor = isOverClickableFeature ? "pointer" : "";
    }

    function isClickableOverlayFeatureAt(
        point: MapMouseEvent["point"],
    ): boolean {
        if (!overlayLayerIds.value.length) {
            return false;
        }

        const features = map.value!.queryRenderedFeatures(point, {
            layers: overlayLayerIds.value,
        });
        return features.some(
            (feature) =>
                isClusterFeature(feature) ||
                feature.properties.resourceinstanceid,
        );
    }

    function ensureHighlightLayers(): void {
        // A new style drops images as well as layers
        if (!map.value!.hasImage(FEATURE_HIGHLIGHT_PIN_IMAGE_ID)) {
            const pixelRatio = window.devicePixelRatio || 1;
            const pinImage = createHighlightPinImage(pixelRatio);
            if (pinImage) {
                map.value!.addImage(FEATURE_HIGHLIGHT_PIN_IMAGE_ID, pinImage, {
                    pixelRatio,
                });
            }
        }

        for (const highlight of HIGHLIGHTS_IN_DRAW_ORDER) {
            for (const sourceId of getHighlightSourceIds(highlight)) {
                if (!map.value!.getSource(sourceId)) {
                    map.value!.addSource(sourceId, {
                        type: "geojson",
                        data: geometriesToFeatureCollection([]),
                    });
                }
            }
            for (const layer of buildHighlightLayers(highlight)) {
                if (!map.value!.getLayer(layer.id)) {
                    map.value!.addLayer(layer);
                }
            }
        }
    }

    // The feature itself in the map's selection style (a magenta line on a
    // dark edge, a magenta dot for a point, a magenta tint inside a polygon),
    // with a pin on top when the highlight has one.
    function buildHighlightLayers(highlight: Highlight): LayerSpecification[] {
        const isPoint = [
            "in",
            ["geometry-type"],
            ["literal", POINT_GEOMETRY_TYPES],
        ] as ExpressionSpecification;
        const isNotPoint = ["!", isPoint] as ExpressionSpecification;
        const isPolygon = [
            "in",
            ["geometry-type"],
            ["literal", POLYGON_GEOMETRY_TYPES],
        ] as ExpressionSpecification;

        const layers: LayerSpecification[] = [
            {
                id: highlight.fillLayerId,
                type: "fill",
                source: highlight.sourceId,
                filter: isPolygon,
                paint: {
                    "fill-color": SELECTION_COLOR,
                    "fill-opacity": SELECTION_FILL_OPACITY,
                },
            },
            {
                id: highlight.outlineEdgeLayerId,
                type: "line",
                source: highlight.sourceId,
                filter: isNotPoint,
                layout: { "line-cap": "round", "line-join": "round" },
                paint: {
                    "line-color": SELECTION_EDGE_COLOR,
                    "line-opacity": SELECTION_EDGE_OPACITY,
                    "line-width": highlight.edgeWidth,
                },
            },
            {
                id: highlight.outlineLayerId,
                type: "line",
                source: highlight.sourceId,
                filter: isNotPoint,
                layout: { "line-cap": "round", "line-join": "round" },
                paint: {
                    "line-color": SELECTION_COLOR,
                    "line-width": highlight.lineWidth,
                },
            },
            {
                id: highlight.pointLayerId,
                type: "circle",
                source: highlight.sourceId,
                filter: isPoint,
                paint: {
                    "circle-radius": FEATURE_HIGHLIGHT_DOT_RADIUS,
                    "circle-color": SELECTION_COLOR,
                    "circle-stroke-color": SELECTION_EDGE_COLOR,
                    "circle-stroke-opacity": SELECTION_EDGE_OPACITY,
                    "circle-stroke-width": FEATURE_HIGHLIGHT_DOT_EDGE_WIDTH,
                },
            },
        ];
        if (highlight.pin) {
            layers.push({
                id: highlight.pin.layerId,
                type: "symbol",
                source: highlight.pin.sourceId,
                layout: {
                    "icon-image": FEATURE_HIGHLIGHT_PIN_IMAGE_ID,
                    "icon-anchor": "bottom",
                    // Puts the pin's tip, not the bottom of its shadow, on
                    // the spot
                    "icon-offset": [0, PIN_IMAGE_HEIGHT - PIN_TIP_Y],
                    "icon-allow-overlap": true,
                    "icon-ignore-placement": true,
                },
            });
        }
        return layers;
    }

    function showFeatureHighlight(geometries: Geometry[]): void {
        showHighlight(POPUP_HIGHLIGHT, geometries);
    }

    function clearFeatureHighlight(): void {
        clearHighlight(POPUP_HIGHLIGHT);
    }

    function showFocusedFeature(geometries: Geometry[]): void {
        showHighlight(FOCUS_HIGHLIGHT, geometries);
    }

    function clearFocusedFeature(): void {
        clearHighlight(FOCUS_HIGHLIGHT);
    }

    function showHighlight(highlight: Highlight, geometries: Geometry[]): void {
        if (!map.value) {
            return;
        }

        ensureHighlightLayers();
        (map.value.getSource(highlight.sourceId) as GeoJSONSource).setData(
            geometriesToFeatureCollection(geometries),
        );
        if (highlight.pin) {
            (
                map.value.getSource(highlight.pin.sourceId) as GeoJSONSource
            ).setData(
                geometriesToFeatureCollection(
                    getHighlightPinPositions(geometries).map((coordinates) => ({
                        type: "Point",
                        coordinates,
                    })),
                ),
            );
        }
    }

    function getHighlightSourceIds(highlight: Highlight): string[] {
        return highlight.pin
            ? [highlight.sourceId, highlight.pin.sourceId]
            : [highlight.sourceId];
    }

    function clearHighlight(highlight: Highlight): void {
        for (const sourceId of getHighlightSourceIds(highlight)) {
            (
                map.value?.getSource(sourceId) as GeoJSONSource | undefined
            )?.setData(geometriesToFeatureCollection([]));
        }
    }

    return {
        popupFeatures,
        popupFeatureIndex,
        popupFeature,
        popupContainer,
        showFeatureHighlight,
        clearFeatureHighlight,
        showFocusedFeature,
        clearFocusedFeature,
        closeFeaturePopup,
        isClickableOverlayFeatureAt,
    };
}
