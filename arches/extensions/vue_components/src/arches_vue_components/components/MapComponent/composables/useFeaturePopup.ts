import { computed, ref, shallowRef, watch } from "vue";

import * as maplibregl from "maplibre-gl";

import { buffer } from "@turf/turf";
import { partition, uniqBy } from "es-toolkit";

import {
    FEATURE_HIGHLIGHT_BUFFER_METERS,
    FEATURE_HIGHLIGHT_OUTLINE_EDGE_LAYER_ID,
    FEATURE_HIGHLIGHT_OUTLINE_LAYER_ID,
    FEATURE_HIGHLIGHT_POINT_EDGE_LAYER_ID,
    FEATURE_HIGHLIGHT_POINT_LAYER_ID,
    FEATURE_HIGHLIGHT_POINT_RADIUS,
    FEATURE_HIGHLIGHT_SOURCE_ID,
    SELECTION_COLOR,
    SELECTION_EDGE_COLOR,
    SELECTION_EDGE_OPACITY,
    SELECTION_EDGE_WIDTH,
    SELECTION_LINE_WIDTH,
} from "@/arches_vue_components/components/MapComponent/constants.ts";
import { fetchClusterResourceIds } from "@/arches_vue_components/components/MapComponent/api.ts";
import { geometriesToFeatureCollection } from "@/arches_vue_components/components/MapComponent/utils/feature-collection.ts";

import type { ComputedRef, Ref, ShallowRef } from "vue";
import type { Feature, Geometry } from "geojson";
import type {
    CircleLayerSpecification,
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

export interface UseFeaturePopupReturn
    extends Pick<
        MapContext,
        | "showFeatureHighlight"
        | "clearFeatureHighlight"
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
        if (!map.value!.getSource(FEATURE_HIGHLIGHT_SOURCE_ID)) {
            map.value!.addSource(FEATURE_HIGHLIGHT_SOURCE_ID, {
                type: "geojson",
                data: geometriesToFeatureCollection([]),
            });
        }
        const isPoint = [
            "in",
            ["geometry-type"],
            ["literal", POINT_GEOMETRY_TYPES],
        ] as ExpressionSpecification;
        const isNotPoint = ["!", isPoint] as ExpressionSpecification;

        // The map's selection style, drawn bottom up: a dark edge, then the
        // magenta line. Shapes get it as an outline of their buffer; points as
        // a ring, whose edge stroke is offset inward so it shows on both sides
        // of the magenta.
        const highlightLayers: LayerSpecification[] = [
            {
                id: FEATURE_HIGHLIGHT_OUTLINE_EDGE_LAYER_ID,
                type: "line",
                source: FEATURE_HIGHLIGHT_SOURCE_ID,
                filter: isNotPoint,
                layout: { "line-join": "round" },
                paint: {
                    "line-color": SELECTION_EDGE_COLOR,
                    "line-opacity": SELECTION_EDGE_OPACITY,
                    "line-width": SELECTION_EDGE_WIDTH,
                },
            },
            {
                id: FEATURE_HIGHLIGHT_OUTLINE_LAYER_ID,
                type: "line",
                source: FEATURE_HIGHLIGHT_SOURCE_ID,
                filter: isNotPoint,
                layout: { "line-join": "round" },
                paint: {
                    "line-color": SELECTION_COLOR,
                    "line-width": SELECTION_LINE_WIDTH,
                },
            },
            ringLayer(
                FEATURE_HIGHLIGHT_POINT_EDGE_LAYER_ID,
                isPoint,
                SELECTION_EDGE_COLOR,
                SELECTION_EDGE_WIDTH,
                SELECTION_EDGE_OPACITY,
            ),
            ringLayer(
                FEATURE_HIGHLIGHT_POINT_LAYER_ID,
                isPoint,
                SELECTION_COLOR,
                SELECTION_LINE_WIDTH,
            ),
        ];
        for (const layer of highlightLayers) {
            if (!map.value!.getLayer(layer.id)) {
                map.value!.addLayer(layer);
            }
        }
    }

    // A circle's stroke is drawn outside its radius, so a wider stroke gets a
    // smaller radius to stay centred on the magenta ring.
    function ringLayer(
        id: string,
        filter: ExpressionSpecification,
        color: string,
        width: number,
        opacity = 1,
    ): CircleLayerSpecification {
        return {
            id,
            type: "circle",
            source: FEATURE_HIGHLIGHT_SOURCE_ID,
            filter,
            paint: {
                "circle-radius":
                    FEATURE_HIGHLIGHT_POINT_RADIUS -
                    (width - SELECTION_LINE_WIDTH) / 2,
                "circle-color": "rgba(0, 0, 0, 0)",
                "circle-stroke-color": color,
                "circle-stroke-opacity": opacity,
                "circle-stroke-width": width,
            },
        };
    }

    function showFeatureHighlight(geometries: Geometry[]): void {
        if (!map.value) {
            return;
        }

        const [pointGeometries, shapeGeometries] = partition(
            geometries,
            (geometry) => POINT_GEOMETRY_TYPES.includes(geometry.type),
        );
        const bufferedShapes = buffer(
            geometriesToFeatureCollection(shapeGeometries),
            FEATURE_HIGHLIGHT_BUFFER_METERS,
            { units: "meters" },
        );

        ensureHighlightLayers();
        (
            map.value.getSource(FEATURE_HIGHLIGHT_SOURCE_ID) as GeoJSONSource
        ).setData({
            type: "FeatureCollection",
            features: [
                ...geometriesToFeatureCollection(pointGeometries).features,
                ...bufferedShapes.features,
            ],
        });
    }

    function clearFeatureHighlight(): void {
        (
            map.value?.getSource(FEATURE_HIGHLIGHT_SOURCE_ID) as
                | GeoJSONSource
                | undefined
        )?.setData(geometriesToFeatureCollection([]));
    }

    return {
        popupFeatures,
        popupFeatureIndex,
        popupFeature,
        popupContainer,
        showFeatureHighlight,
        clearFeatureHighlight,
        closeFeaturePopup,
        isClickableOverlayFeatureAt,
    };
}
