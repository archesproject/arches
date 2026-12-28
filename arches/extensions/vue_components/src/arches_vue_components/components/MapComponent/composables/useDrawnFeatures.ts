import { nextTick, ref, shallowRef, toValue } from "vue";

import MapboxDraw from "@mapbox/mapbox-gl-draw";
import { LngLat } from "maplibre-gl";

import { useToast } from "openvue/usetoast";
import { useGettext } from "vue3-gettext";

import { fetchDrawnFeaturesBuffer } from "@/arches_vue_components/components/MapComponent/api.ts";

import {
    BUFFER_FILL_COLOR,
    BUFFER_FILL_OPACITY,
    BUFFER_LAYER_ID,
    DIRECT_SELECT,
    DRAW_LAYER_ID_PREFIX,
    DRAW_LINE_STRING,
    DRAW_MODE_CHANGE_EVENT,
    DRAW_POINT,
    DRAW_POLYGON,
    DRAW_CREATE_EVENT,
    DRAW_DELETE_EVENT,
    DRAW_SELECTION_CHANGE_EVENT,
    DRAW_UPDATE_EVENT,
    EMPTY_FEATURE_COLLECTION,
    FIT_TO_FEATURES_MAX_ZOOM,
    FULL_TURN_DEGREES,
    GEOMETRY_TYPE_POINT,
    METERS,
    SIMPLE_SELECT,
    STATIC,
} from "@/arches_vue_components/components/MapComponent/constants.ts";
import {
    getContinuousBounds,
    toContinuousFeatures,
    toRfc7946Feature,
} from "@/arches_vue_components/components/MapComponent/utils/antimeridian.ts";
import { onDrawEvent } from "@/arches_vue_components/components/MapComponent/utils/draw-events.ts";
import { getFitToFeaturesPadding } from "@/arches_vue_components/components/MapComponent/utils/fit-to-features-padding.ts";

import type { MaybeRefOrGetter, Ref, ShallowRef } from "vue";
import type { Feature, FeatureCollection } from "geojson";
import type {
    GeoJSONSource,
    Map as MaplibreMap,
    MapGeoJSONFeature,
    MapMouseEvent,
    MapTouchEvent,
} from "maplibre-gl";

import type { DrawEvent } from "@/arches_vue_components/components/MapComponent/utils/draw-events.ts";
import type { MapComponentEmit } from "@/arches_vue_components/components/MapComponent/composables/useMapContext.ts";
import type {
    DrawMode,
    MapContext,
} from "@/arches_vue_components/components/MapComponent/types.ts";

type DrawPointerEvent = MapMouseEvent | MapTouchEvent;
type DrawPointerHandler = (
    this: unknown,
    state: unknown,
    event: DrawPointerEvent,
) => void;
interface DrawingMode {
    onSetup: (this: unknown, options: unknown) => unknown;
    onClick: DrawPointerHandler;
    onTap: DrawPointerHandler;
    onMouseMove: DrawPointerHandler;
}

const STATIC_MODE = {
    onSetup(this: { setActionableState: () => void }): Record<string, never> {
        this.setActionableState();
        return {};
    },
    toDisplayFeatures(
        _state: unknown,
        geojson: Feature,
        display: (geojson: Feature) => void,
    ): void {
        display(geojson);
    },
};

export interface UseDrawnFeaturesReturn
    extends Pick<
        MapContext,
        | "drawnFeatures"
        | "selectedDrawnFeature"
        | "activeDrawMode"
        | "setDrawMode"
        | "selectDrawnFeature"
        | "deselectDrawnFeature"
        | "editDrawnFeature"
        | "deleteDrawnFeature"
        | "deleteSelectedDrawnFeature"
        | "deleteAllDrawnFeatures"
        | "setBufferForSelectedFeature"
        | "setBufferForFeature"
        | "addFeatures"
        | "updateDrawnFeature"
        | "fitToFeatures"
        | "isFeatureClickBlockedByDrawing"
    > {
    setupDraw: (
        isClickableOverlayFeatureAt: (point: MapMouseEvent["point"]) => boolean,
    ) => void;
    addBufferLayer: () => void;
    isActivelyDrawingOrEditing: () => boolean;
    deselectDrawnFeatureIfSelected: () => void;
    replaceDrawnFeatures: (featureCollection: FeatureCollection | null) => void;
}

export function useDrawnFeatures(
    map: ShallowRef<MaplibreMap | null>,
    props: {
        value: MaybeRefOrGetter<FeatureCollection | null>;
        maxFeatures?: number;
        isReadOnly?: boolean;
        openPopupsInsideDrawnShapes?: boolean;
    },
    emit: MapComponentEmit,
    floatingPanelElement: MaybeRefOrGetter<HTMLElement | undefined>,
): UseDrawnFeaturesReturn {
    const toast = useToast();
    const { $gettext } = useGettext();

    const selectedDrawnFeature: Ref<Feature | null> = ref(null);
    const drawnFeatures = shallowRef<Feature[]>([]);
    const activeDrawMode = ref<DrawMode | null>(null);

    let draw: InstanceType<typeof MapboxDraw>;
    let currentBufferData: FeatureCollection = {
        type: "FeatureCollection",
        features: [],
    };
    // Each updateDrawnFeatures() call claims the next token; a call whose
    // async buffer fetch resolves after a newer call has already started
    // (e.g. a stale buffer request outliving a subsequent "clear all") is no
    // longer the latest, so it must not clobber the buffer layer or re-emit
    // its now-outdated feature collection.
    let latestUpdateDrawnFeaturesToken = 0;
    let cameraWrapOffset = 0;
    let drawingStartWrapOffset = 0;
    let previousCenterLongitude = 0;

    function isActivelyDrawingOrEditing(): boolean {
        return (
            draw &&
            draw.getMode() !== SIMPLE_SELECT &&
            draw.getMode() !== STATIC
        );
    }

    function isFeatureClickBlockedByDrawing(
        point: MapMouseEvent["point"],
    ): boolean {
        if (isActivelyDrawingOrEditing()) {
            return true;
        }

        const topFeature = map.value!.queryRenderedFeatures(point)[0];
        if (
            props.openPopupsInsideDrawnShapes &&
            topFeature?.layer.type === "fill"
        ) {
            return false;
        }
        return topFeature?.layer.id.startsWith(DRAW_LAYER_ID_PREFIX);
    }

    function setupDraw(
        isClickableOverlayFeatureAt: (point: MapMouseEvent["point"]) => boolean,
    ): void {
        const defaultSimpleSelectMode = MapboxDraw.modes[SIMPLE_SELECT];
        let simpleSelectMode = defaultSimpleSelectMode;
        if (props.openPopupsInsideDrawnShapes) {
            simpleSelectMode = {
                ...defaultSimpleSelectMode,
                clickOnFeature(
                    this: {
                        clickAnywhere: (
                            state: unknown,
                            event: MapMouseEvent,
                        ) => void;
                    },
                    state: unknown,
                    event: MapMouseEvent & {
                        featureTarget: MapGeoJSONFeature;
                    },
                ): void {
                    if (
                        event.featureTarget.layer.type === "fill" &&
                        isClickableOverlayFeatureAt(event.point)
                    ) {
                        this.clickAnywhere(state, event);
                        return;
                    }
                    defaultSimpleSelectMode.clickOnFeature.call(
                        this,
                        state,
                        event,
                    );
                },
            };
        }

        draw = new MapboxDraw({
            modes: {
                ...MapboxDraw.modes,
                [SIMPLE_SELECT]: simpleSelectMode,
                [STATIC]: STATIC_MODE,
                [DRAW_POLYGON]: withDrawingFrame(
                    MapboxDraw.modes[DRAW_POLYGON],
                ),
                [DRAW_LINE_STRING]: withDrawingFrame(
                    MapboxDraw.modes[DRAW_LINE_STRING],
                ),
            },
            defaultMode: props.isReadOnly ? STATIC : SIMPLE_SELECT,
            displayControlsDefault: false,
            controls: {
                point: false,
                line_string: false,
                polygon: false,
                trash: false,
            },
        });

        map.value!.addControl(draw);

        previousCenterLongitude = map.value!.getCenter().lng;
        map.value!.on("move", trackCameraWrap);

        const featureCollection = toValue(props.value);
        if (featureCollection?.features?.length) {
            for (const feature of toContinuousFeatures(
                featureCollection.features,
            )) {
                draw.add(feature);
            }

            updateDrawnFeatures({ shouldEmitValueChange: false });
        }

        onDrawEvent(map.value!, DRAW_CREATE_EVENT, (drawEvent: DrawEvent) => {
            if (
                props.maxFeatures != null &&
                draw.getAll().features.length > props.maxFeatures
            ) {
                const rejectedIds = drawEvent.features.map(
                    (feature) => feature.id as string,
                );
                draw.delete(rejectedIds);
                notifyMaxFeaturesReached();
                updateDrawnFeatures();
                return;
            }

            updateDrawnFeatures({ shouldFitBounds: true });
        });
        onDrawEvent(map.value!, DRAW_UPDATE_EVENT, (drawEvent: DrawEvent) => {
            selectedDrawnFeature.value = drawEvent.features[0] ?? null;
            updateDrawnFeatures();
        });
        onDrawEvent(map.value!, DRAW_DELETE_EVENT, handleDrawnFeaturesDeleted);
        onDrawEvent(map.value!, DRAW_SELECTION_CHANGE_EVENT, () => {
            selectedDrawnFeature.value = draw.getSelected().features[0] ?? null;
        });
        onDrawEvent(map.value!, DRAW_MODE_CHANGE_EVENT, () => {
            activeDrawMode.value = null;
            map.value!.getCanvas().style.cursor = "";
        });
    }

    function replaceDrawnFeatures(
        featureCollection: FeatureCollection | null,
    ): void {
        if (!featureCollection) {
            draw?.set(EMPTY_FEATURE_COLLECTION);
            return;
        }
        draw?.set({
            ...featureCollection,
            features: toContinuousFeatures(featureCollection.features),
        });
    }

    function trackCameraWrap(): void {
        const centerLongitude = map.value!.getCenter().lng;
        const longitudeStep = centerLongitude - previousCenterLongitude;
        if (Math.abs(longitudeStep) > FULL_TURN_DEGREES / 2) {
            cameraWrapOffset -=
                FULL_TURN_DEGREES *
                Math.round(longitudeStep / FULL_TURN_DEGREES);
        }
        previousCenterLongitude = centerLongitude;
    }

    function toDrawingFrame(event: DrawPointerEvent): DrawPointerEvent {
        const longitudeOffset = cameraWrapOffset - drawingStartWrapOffset;
        if (longitudeOffset === 0) {
            return event;
        }
        return Object.create(event, {
            lngLat: {
                value: new LngLat(
                    event.lngLat.lng + longitudeOffset,
                    event.lngLat.lat,
                ),
            },
        });
    }

    function withDrawingFrame(drawingMode: DrawingMode): DrawingMode {
        return {
            ...drawingMode,
            onSetup(options) {
                drawingStartWrapOffset = cameraWrapOffset;
                return drawingMode.onSetup.call(this, options);
            },
            onClick(state, event) {
                drawingMode.onClick.call(this, state, toDrawingFrame(event));
            },
            onTap(state, event) {
                drawingMode.onTap.call(this, state, toDrawingFrame(event));
            },
            onMouseMove(state, event) {
                drawingMode.onMouseMove.call(
                    this,
                    state,
                    toDrawingFrame(event),
                );
            },
        };
    }

    function addBufferLayer(): void {
        if (!map.value!.getSource(BUFFER_LAYER_ID)) {
            map.value!.addSource(BUFFER_LAYER_ID, {
                type: "geojson",
                data: currentBufferData,
            });
        }
        if (!map.value!.getLayer(BUFFER_LAYER_ID)) {
            map.value!.addLayer({
                id: BUFFER_LAYER_ID,
                type: "fill",
                source: BUFFER_LAYER_ID,
                layout: {},
                paint: {
                    "fill-color": BUFFER_FILL_COLOR,
                    "fill-opacity": BUFFER_FILL_OPACITY,
                },
            });
        }
    }

    function notifyMaxFeaturesReached(): void {
        toast.add({
            severity: "error",
            summary: $gettext("Feature limit reached"),
            detail: $gettext(
                "Only %{max} feature(s) can be drawn on this map.",
                { max: String(props.maxFeatures) },
            ),
            life: 5000,
            group: "map-component",
        });
    }

    function handleDrawnFeaturesDeleted(): void {
        selectedDrawnFeature.value = null;
        updateDrawnFeatures();
    }

    async function updateDrawnFeatures({
        shouldEmitValueChange = true,
        shouldFitBounds = false,
        featureToFitWithBuffer = null,
    }: {
        shouldEmitValueChange?: boolean;
        shouldFitBounds?: boolean;
        // Fits the map to this feature and its buffer once that is worked out
        featureToFitWithBuffer?: Feature | null;
    } = {}): Promise<void> {
        const updateToken = ++latestUpdateDrawnFeaturesToken;

        const drawnFeatureCollection = draw.getAll() as FeatureCollection;
        drawnFeatures.value = drawnFeatureCollection.features;

        for (const feature of drawnFeatureCollection.features) {
            feature.properties!.buffer_distance ??= 0;
            feature.properties!.buffer_units ??= METERS;
        }

        const featuresToBuffer = drawnFeatureCollection.features.filter(
            (feature) => feature.properties!.buffer_distance,
        );
        let bufferedFeatures: Feature[] = [];
        try {
            if (featuresToBuffer.length) {
                const bufferedFeatureCollection =
                    await fetchDrawnFeaturesBuffer({
                        type: "FeatureCollection",
                        features: featuresToBuffer,
                    });
                bufferedFeatures = bufferedFeatureCollection.features;
            }
        } catch (error) {
            console.error("Error buffering drawn features:", error);
        }

        if (updateToken !== latestUpdateDrawnFeaturesToken) {
            return;
        }

        currentBufferData = {
            type: "FeatureCollection",
            features: bufferedFeatures,
        };
        map
            .value!.getSource<GeoJSONSource>(BUFFER_LAYER_ID)
            ?.setData(currentBufferData);

        if (shouldFitBounds) {
            fitToFeatures([
                ...drawnFeatureCollection.features,
                ...bufferedFeatures,
            ]);
        } else if (featureToFitWithBuffer) {
            // The server returns one buffer per feature, in the order sent
            const bufferIndex = featuresToBuffer.findIndex(
                (feature) => feature.id === featureToFitWithBuffer.id,
            );
            const buffer = bufferedFeatures[bufferIndex];
            fitToFeatures(
                buffer
                    ? [featureToFitWithBuffer, buffer]
                    : [featureToFitWithBuffer],
            );
        }

        if (shouldEmitValueChange) {
            emit("update:value", {
                ...drawnFeatureCollection,
                features: drawnFeatureCollection.features.map(toRfc7946Feature),
            });
        }
    }

    function setDrawMode(mode: DrawMode | null): void {
        if (!mode || !draw) {
            activeDrawMode.value = null;
            if (map.value) {
                map.value.getCanvas().style.cursor = "";
            }
            draw?.changeMode(SIMPLE_SELECT);
            return;
        }

        activeDrawMode.value = mode;
        map.value!.getCanvas().style.cursor = "crosshair";

        if (mode === "point") {
            draw.changeMode(DRAW_POINT);
        } else if (mode === "line") {
            draw.changeMode(DRAW_LINE_STRING);
        } else if (mode === "polygon") {
            draw.changeMode(DRAW_POLYGON);
        }
    }

    function selectDrawnFeature(feature: Feature): void {
        selectedDrawnFeature.value = feature;
        draw?.changeMode(SIMPLE_SELECT, { featureIds: [String(feature.id)] });
    }

    function deselectDrawnFeature(): void {
        selectedDrawnFeature.value = null;
        draw?.changeMode(SIMPLE_SELECT);
    }

    function deselectDrawnFeatureIfSelected(): void {
        if (
            draw?.getMode() === SIMPLE_SELECT &&
            draw.getSelectedIds().length > 0
        ) {
            deselectDrawnFeature();
        }
    }

    function editDrawnFeature(feature: Feature): void {
        const featureId = String(feature.id);
        selectedDrawnFeature.value = feature;
        map.value!.getCanvas().style.cursor = "";

        if (feature.geometry.type === GEOMETRY_TYPE_POINT) {
            draw.changeMode(SIMPLE_SELECT, { featureIds: [featureId] });
        } else {
            draw.changeMode(DIRECT_SELECT, { featureId });
        }
    }

    function deleteDrawnFeature(feature: Feature): void {
        draw.delete(String(feature.id));
        handleDrawnFeaturesDeleted();
    }

    function deleteSelectedDrawnFeature(): void {
        if (!draw) {
            return;
        }

        const selectedFeatures = draw.getSelected();
        if (selectedFeatures.features.length) {
            draw.delete(selectedFeatures.features[0].id as string);
            handleDrawnFeaturesDeleted();
        }
    }

    function deleteAllDrawnFeatures(): void {
        if (!draw) {
            return;
        }

        draw.deleteAll();
        handleDrawnFeaturesDeleted();
    }

    function setBufferForSelectedFeature(
        distance: number,
        units: string,
    ): void {
        if (selectedDrawnFeature.value) {
            setBufferForFeature(selectedDrawnFeature.value, distance, units);
        }
    }

    function setBufferForFeature(
        feature: Feature,
        distance: number,
        units: string,
    ): void {
        feature.properties!.buffer_distance = distance;
        feature.properties!.buffer_units = units;

        draw.add(feature);
        updateDrawnFeatures({
            featureToFitWithBuffer: distance > 0 ? feature : null,
        });
    }

    function addFeatures(features: Feature[]): boolean {
        if (!draw || !features.length) {
            return false;
        }

        const projectedCount = draw.getAll().features.length + features.length;
        if (props.maxFeatures != null && projectedCount > props.maxFeatures) {
            notifyMaxFeaturesReached();
            return false;
        }

        for (const feature of toContinuousFeatures(features)) {
            draw.add(feature);
        }

        updateDrawnFeatures({ shouldFitBounds: true });
        return true;
    }

    function updateDrawnFeature(feature: Feature): void {
        draw.add(feature);
        updateDrawnFeatures({ shouldFitBounds: true });
    }

    async function fitToFeatures(
        features: Feature[],
        { animate = true }: { animate?: boolean } = {},
    ): Promise<void> {
        if (!features.length) {
            return;
        }

        await nextTick();
        map.value!.fitBounds(getContinuousBounds(features), {
            padding: getFitToFeaturesPadding(
                map.value!.getContainer().getBoundingClientRect(),
                toValue(floatingPanelElement)?.getBoundingClientRect(),
            ),
            maxZoom: FIT_TO_FEATURES_MAX_ZOOM,
            animate,
        });
    }

    return {
        drawnFeatures,
        selectedDrawnFeature,
        activeDrawMode,
        setupDraw,
        addBufferLayer,
        isActivelyDrawingOrEditing,
        isFeatureClickBlockedByDrawing,
        deselectDrawnFeatureIfSelected,
        replaceDrawnFeatures,
        setDrawMode,
        selectDrawnFeature,
        deselectDrawnFeature,
        editDrawnFeature,
        deleteDrawnFeature,
        deleteSelectedDrawnFeature,
        deleteAllDrawnFeatures,
        setBufferForSelectedFeature,
        setBufferForFeature,
        addFeatures,
        updateDrawnFeature,
        fitToFeatures,
    };
}
