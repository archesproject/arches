import { describe, expect, it } from "vitest";

import { findClickedGeometry } from "@/arches_vue_components/components/MapComponent/utils/clicked-geometry.ts";

import type { Feature, Geometry } from "geojson";

import type { ResourceDescriptorGeometry } from "@/arches_vue_components/components/MapComponent/types.ts";

const NEAR_POINT: Geometry = { type: "Point", coordinates: [10, 10] };
const FAR_LINE: Geometry = {
    type: "LineString",
    coordinates: [
        [20, 20],
        [21, 21],
    ],
};
const SQUARE: Geometry = {
    type: "Polygon",
    coordinates: [
        [
            [0, 0],
            [4, 0],
            [4, 4],
            [0, 4],
            [0, 0],
        ],
    ],
};

function descriptorGeometry(
    tileid: string,
    features: { id: string; geometry: Geometry }[],
): ResourceDescriptorGeometry {
    return {
        tileid,
        nodegroup_id: "nodegroup",
        provisional: false,
        geom: {
            type: "FeatureCollection",
            features: features.map(({ id, geometry }) => ({
                type: "Feature",
                id,
                properties: {},
                geometry,
            })),
        },
    };
}

function clicked(
    geometry: Geometry,
    properties: Record<string, unknown> = {},
): Feature {
    return { type: "Feature", properties, geometry };
}

describe("findClickedGeometry", () => {
    it("matches the feature id an overlay sends", () => {
        const geometries = [
            descriptorGeometry("tile-1", [
                { id: "feature-a", geometry: NEAR_POINT },
                { id: "feature-b", geometry: FAR_LINE },
            ]),
        ];

        expect(
            findClickedGeometry(
                geometries,
                clicked(NEAR_POINT, { featureid: "feature-b" }),
            ),
        ).toEqual(FAR_LINE);
    });

    it("keeps to the clicked feature's card", () => {
        const geometries = [
            descriptorGeometry("tile-1", [
                { id: "feature-a", geometry: NEAR_POINT },
            ]),
            descriptorGeometry("tile-2", [
                { id: "feature-b", geometry: FAR_LINE },
            ]),
        ];

        expect(
            findClickedGeometry(
                geometries,
                clicked(NEAR_POINT, { tileid: "tile-2" }),
            ),
        ).toEqual(FAR_LINE);
    });

    it("takes a resource's only geometry", () => {
        const geometries = [
            descriptorGeometry("tile-1", [
                { id: "feature-a", geometry: SQUARE },
            ]),
        ];

        expect(findClickedGeometry(geometries, clicked(NEAR_POINT))).toEqual(
            SQUARE,
        );
    });

    it("picks the geometry closest to the clicked feature", () => {
        const geometries = [
            descriptorGeometry("tile-1", [
                { id: "feature-a", geometry: FAR_LINE },
                { id: "feature-b", geometry: SQUARE },
                { id: "feature-c", geometry: NEAR_POINT },
            ]),
        ];

        expect(
            findClickedGeometry(
                geometries,
                clicked({ type: "Point", coordinates: [2, 2] }),
            ),
        ).toEqual(SQUARE);
        expect(
            findClickedGeometry(
                geometries,
                clicked({ type: "Point", coordinates: [10.1, 10] }),
            ),
        ).toEqual(NEAR_POINT);
    });

    it("finds nothing for a resource without geometries", () => {
        expect(findClickedGeometry([], clicked(NEAR_POINT))).toBeNull();
    });
});
