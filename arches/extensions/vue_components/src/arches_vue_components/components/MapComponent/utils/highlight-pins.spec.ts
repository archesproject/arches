import { describe, expect, it } from "vitest";
import { booleanPointInPolygon } from "@turf/turf";

import { getHighlightPinPositions } from "@/arches_vue_components/components/MapComponent/utils/highlight-pins.ts";

import type { Polygon } from "geojson";

const L_SHAPE: Polygon = {
    type: "Polygon",
    coordinates: [
        [
            [0, 0],
            [4, 0],
            [4, 1],
            [1, 1],
            [1, 4],
            [0, 4],
            [0, 0],
        ],
    ],
};

describe("getHighlightPinPositions", () => {
    it("pins a point, and each point of a multipoint", () => {
        expect(
            getHighlightPinPositions([
                { type: "Point", coordinates: [10, 20] },
                {
                    type: "MultiPoint",
                    coordinates: [
                        [1, 2],
                        [3, 4],
                    ],
                },
            ]),
        ).toEqual([
            [10, 20],
            [1, 2],
            [3, 4],
        ]);
    });

    it("pins a line halfway along its length, not at a vertex", () => {
        const [position] = getHighlightPinPositions([
            {
                type: "LineString",
                coordinates: [
                    [0, 0],
                    [0.001, 0],
                    [0.003, 0],
                ],
            },
        ]);

        expect(position[0]).toBeCloseTo(0.0015, 6);
        expect(position[1]).toBeCloseTo(0, 6);
    });

    it("pins inside a polygon whose centroid lies outside it", () => {
        const [position] = getHighlightPinPositions([L_SHAPE]);

        expect(booleanPointInPolygon(position, L_SHAPE)).toBe(true);
    });

    it("pins only the largest part of a multipolygon", () => {
        const positions = getHighlightPinPositions([
            {
                type: "MultiPolygon",
                coordinates: [
                    [
                        [
                            [50, 50],
                            [50.01, 50],
                            [50.01, 50.01],
                            [50, 50],
                        ],
                    ],
                    L_SHAPE.coordinates,
                ],
            },
        ]);

        expect(positions).toHaveLength(1);
        expect(booleanPointInPolygon(positions[0], L_SHAPE)).toBe(true);
    });

    it("pins only the longest part of a multiline", () => {
        const positions = getHighlightPinPositions([
            {
                type: "MultiLineString",
                coordinates: [
                    [
                        [0, 0],
                        [0.001, 0],
                    ],
                    [
                        [10, 0],
                        [10, 2],
                    ],
                ],
            },
        ]);

        expect(positions).toHaveLength(1);
        expect(positions[0][0]).toBeCloseTo(10, 6);
        expect(positions[0][1]).toBeCloseTo(1, 2);
    });

    it("pins each geometry in a collection, once per spot", () => {
        expect(
            getHighlightPinPositions([
                {
                    type: "GeometryCollection",
                    geometries: [
                        { type: "Point", coordinates: [5, 5] },
                        { type: "Point", coordinates: [5, 5] },
                        { type: "Point", coordinates: [6, 6] },
                    ],
                },
            ]),
        ).toEqual([
            [5, 5],
            [6, 6],
        ]);
    });
});
