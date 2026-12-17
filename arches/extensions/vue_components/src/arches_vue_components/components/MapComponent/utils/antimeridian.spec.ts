import { describe, expect, it } from "vitest";

import { bbox } from "@turf/turf";

import {
    getContinuousBounds,
    toContinuousFeatures,
    toRfc7946Feature,
} from "@/arches_vue_components/components/MapComponent/utils/antimeridian.ts";

import type { Feature, Geometry, MultiLineString, MultiPolygon } from "geojson";

function toFeature(geometry: Geometry): Feature {
    return { type: "Feature", id: "drawn", properties: {}, geometry };
}

function toStoredPieces(feature: Feature): Feature[] {
    const geometry = feature.geometry as MultiPolygon | MultiLineString;
    return geometry.coordinates.map((part) =>
        toFeature({
            type: geometry.type.replace("Multi", ""),
            coordinates: part,
        } as Geometry),
    );
}

const BOX_ACROSS_ANTIMERIDIAN = toFeature({
    type: "Polygon",
    coordinates: [
        [
            [159.98, -47.9],
            [204.81, -47.9],
            [204.81, 66.08],
            [159.98, 66.08],
            [159.98, -47.9],
        ],
    ],
});

describe("antimeridian", () => {
    it("splits a polygon drawn across the antimeridian and rejoins it as drawn", () => {
        const split = toRfc7946Feature(BOX_ACROSS_ANTIMERIDIAN);
        const [rejoined] = toContinuousFeatures([split]);

        expect(split.geometry.type).toBe("MultiPolygon");
        expect(bbox(split)).toEqual([-180, -47.9, 180, 66.08]);
        expect(rejoined.geometry.type).toBe("Polygon");
        expect(bbox(rejoined)).toEqual(bbox(BOX_ACROSS_ANTIMERIDIAN));
        expect(
            (rejoined.geometry as { coordinates: number[][][] }).coordinates[0],
        ).toHaveLength(5);
    });

    it("leaves geometry inside the world untouched", () => {
        const feature = toFeature({
            type: "Polygon",
            coordinates: [
                [
                    [-10, 35],
                    [10, 35],
                    [10, 60],
                    [-10, 60],
                    [-10, 35],
                ],
            ],
        });

        expect(toRfc7946Feature(feature)).toBe(feature);
        expect(toContinuousFeatures([feature])[0]).toBe(feature);
    });

    it("wraps a polygon drawn on the next copy of the world", () => {
        const wrapped = toRfc7946Feature(
            toFeature({
                type: "Polygon",
                coordinates: [
                    [
                        [200, 17],
                        [208, 17],
                        [208, 24],
                        [200, 24],
                        [200, 17],
                    ],
                ],
            }),
        );

        expect(wrapped.geometry.type).toBe("Polygon");
        expect(bbox(wrapped)).toEqual([-160, 17, -152, 24]);
    });

    it("rejoins a line split at the antimeridian whichever way it was drawn", () => {
        const eastward = toFeature({
            type: "LineString",
            coordinates: [
                [172.25, -15.77],
                [181.48, -3.11],
                [193.19, 8.4],
            ],
        });
        const westward = toFeature({
            type: "LineString",
            coordinates: [
                [193.19, 8.4],
                [181.48, -3.11],
                [172.25, -15.77],
            ],
        });

        for (const line of [eastward, westward]) {
            const split = toRfc7946Feature(line);
            expect(split.geometry.type).toBe("MultiLineString");
            expect(
                toContinuousFeatures(toStoredPieces(split)).map(
                    (feature) => feature.geometry,
                ),
            ).toEqual([line.geometry]);
        }
    });

    it("rejoins pieces stored as separate features and leaves an unrelated piece alone", () => {
        const unrelatedPiece = toFeature({
            type: "Polygon",
            coordinates: [
                [
                    [-180, 70],
                    [-170, 70],
                    [-170, 80],
                    [-180, 80],
                    [-180, 70],
                ],
            ],
        });

        const continuousFeatures = toContinuousFeatures([
            ...toStoredPieces(toRfc7946Feature(BOX_ACROSS_ANTIMERIDIAN)),
            unrelatedPiece,
        ]);

        expect(continuousFeatures[0].geometry.type).toBe("Polygon");
        expect(continuousFeatures.map((feature) => bbox(feature))).toEqual([
            bbox(BOX_ACROSS_ANTIMERIDIAN),
            bbox(unrelatedPiece),
        ]);
    });

    it("rejoins pieces of shapes that reach far west of the antimeridian", () => {
        const polygonFromAsia = toFeature({
            type: "Polygon",
            coordinates: [
                [
                    [119.3031, 20.8418],
                    [228.3849, 16.6298],
                    [199.5541, 0.7945],
                    [117.1339, 4.6153],
                    [119.3031, 20.8418],
                ],
            ],
        });
        const lineFromAsia = toFeature({
            type: "LineString",
            coordinates: [
                [103.8198, 1.3521],
                [204.9, 19.7],
            ],
        });

        for (const shape of [polygonFromAsia, lineFromAsia]) {
            const [rejoined, ...others] = toContinuousFeatures(
                toStoredPieces(toRfc7946Feature(shape)),
            );
            expect(others).toEqual([]);
            expect(rejoined.geometry.type).toBe(shape.geometry.type);
        }
    });

    it("leaves a MultiPolygon alone when its halves do not line up", () => {
        const misaligned = toFeature({
            type: "MultiPolygon",
            coordinates: [
                [
                    [
                        [170, -20],
                        [180, -20],
                        [180, 0],
                        [170, 0],
                        [170, -20],
                    ],
                ],
                [
                    [
                        [-180, -20.000001],
                        [-170, -20],
                        [-170, 0],
                        [-180, 0],
                        [-180, -20.000001],
                    ],
                ],
            ],
        });

        expect(toContinuousFeatures([misaligned])[0].geometry).toEqual(
            misaligned.geometry,
        );
    });

    it("keeps shapes apart when they only overlap at the antimeridian", () => {
        const overlappingBox = toFeature({
            type: "Polygon",
            coordinates: [
                [
                    [175, -10],
                    [200, -10],
                    [200, 75],
                    [175, 75],
                    [175, -10],
                ],
            ],
        });

        const continuousFeatures = toContinuousFeatures([
            ...toStoredPieces(toRfc7946Feature(BOX_ACROSS_ANTIMERIDIAN)),
            ...toStoredPieces(toRfc7946Feature(overlappingBox)),
        ]);

        expect(continuousFeatures.map((feature) => bbox(feature))).toEqual([
            bbox(BOX_ACROSS_ANTIMERIDIAN),
            bbox(overlappingBox),
        ]);
    });

    it("keeps features with different properties apart", () => {
        const [westernPiece, easternPiece] = toStoredPieces(
            toRfc7946Feature(BOX_ACROSS_ANTIMERIDIAN),
        );
        const features = [
            { ...westernPiece, properties: { name: "Wallis" } },
            { ...easternPiece, properties: { name: "Fiji" } },
        ];

        expect(toContinuousFeatures(features)).toEqual(features);
    });

    it("bounds features on both sides of the antimeridian without spanning the world", () => {
        const bounds = getContinuousBounds([
            toFeature({ type: "Point", coordinates: [179, -17] }),
            toFeature({ type: "Point", coordinates: [-179, -16] }),
            toRfc7946Feature(BOX_ACROSS_ANTIMERIDIAN),
        ]);

        expect(bounds).toEqual([
            [159.98, -47.9],
            [204.81, 66.08],
        ]);
    });
});
