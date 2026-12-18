import {
    bbox,
    bboxClip,
    bboxPolygon,
    cleanCoords,
    intersect,
    lineString,
    polygon,
    union,
} from "@turf/turf";
import { isEqual } from "es-toolkit";

import { FULL_TURN_DEGREES } from "@/arches_vue_components/components/MapComponent/constants.ts";

import type {
    BBox,
    Feature,
    Geometry,
    GeometryCollection,
    LineString,
    MultiLineString,
    MultiPolygon,
    Polygon,
    Position,
} from "geojson";

type NestedPositions = Position | NestedPositions[];
type CoordinateGeometry = Exclude<Geometry, GeometryCollection>;
type PolygonalGeometry = Polygon | MultiPolygon;
type LinearGeometry = LineString | MultiLineString;
type LongitudeRange = [number, number];
type LatitudeRange = [number, number];

const WORLD_WEST = -180;
const WORLD_EAST = 180;

export function toRfc7946Feature(feature: Feature): Feature {
    const geometry = feature.geometry;
    if (geometry.type === "GeometryCollection" || isInsideWorld(geometry)) {
        return feature;
    }
    return { ...feature, geometry: splitGeometry(geometry) };
}

export function toContinuousFeatures(features: Feature[]): Feature[] {
    const featureGroups: Feature[][] = [];
    for (const feature of features) {
        let meetingGroups: Feature[][] = [];
        if (touchesWorldEdge(feature.geometry)) {
            meetingGroups = featureGroups.filter((featureGroup) =>
                featureGroup.some((groupedFeature) =>
                    isSamePieceOfShape(groupedFeature, feature),
                ),
            );
        }
        if (meetingGroups.length === 0) {
            featureGroups.push([feature]);
            continue;
        }
        const [firstMeetingGroup, ...laterMeetingGroups] = meetingGroups;
        firstMeetingGroup.push(...laterMeetingGroups.flat(), feature);
        for (const laterMeetingGroup of laterMeetingGroups) {
            featureGroups.splice(featureGroups.indexOf(laterMeetingGroup), 1);
        }
    }
    return featureGroups.map(joinFeatureGroup);
}

function toContinuousFeature(feature: Feature): Feature {
    const geometry = feature.geometry;
    if (geometry.type === "MultiPolygon" && touchesBothWorldEdges(geometry)) {
        return { ...feature, geometry: joinMatchingParts(geometry) };
    }
    if (
        geometry.type === "MultiLineString" &&
        touchesBothWorldEdges(geometry)
    ) {
        return { ...feature, geometry: joinLinear(geometry) };
    }
    return feature;
}

export function getContinuousBounds(
    features: Feature[],
): [[number, number], [number, number]] {
    const extents = features.map((feature) =>
        bbox(toContinuousFeature(feature)),
    );
    const south = Math.min(...extents.map((extent) => extent[1]));
    const north = Math.max(...extents.map((extent) => extent[3]));
    const [west, east] = getCoveringLongitudeRange(
        extents.map((extent) => [extent[0], extent[2]]),
    );
    return [
        [west, south],
        [east, north],
    ];
}

function isInsideWorld(geometry: CoordinateGeometry): boolean {
    const [west, , east] = bbox(geometry);
    return west >= WORLD_WEST && east <= WORLD_EAST;
}

function touchesBothWorldEdges(geometry: CoordinateGeometry): boolean {
    const [west, , east] = bbox(geometry);
    return west === WORLD_WEST && east === WORLD_EAST;
}

function touchesWorldEdge(geometry: Geometry): boolean {
    const [west, , east] = bbox(geometry);
    return west === WORLD_WEST || east === WORLD_EAST;
}

function getPolygons(geometry: PolygonalGeometry): Position[][][] {
    if (geometry.type === "Polygon") {
        return [geometry.coordinates];
    }
    return geometry.coordinates;
}

function getLines(geometry: LinearGeometry): Position[][] {
    if (geometry.type === "LineString") {
        return [geometry.coordinates];
    }
    return geometry.coordinates;
}

function getSeamLatitudeRanges(
    geometry: Geometry,
    seamLongitude: number,
): LatitudeRange[] {
    switch (geometry.type) {
        case "LineString":
        case "MultiLineString":
            return getLines(geometry)
                .flatMap((line) => [line[0], line[line.length - 1]])
                .filter(([longitude]) => longitude === seamLongitude)
                .map(([, latitude]) => [latitude, latitude]);
        case "Polygon":
        case "MultiPolygon":
            return getPolygons(geometry)
                .flat()
                .flatMap((ring) =>
                    ring
                        .slice(1)
                        .map((end, index): [Position, Position] => [
                            ring[index],
                            end,
                        ]),
                )
                .filter(
                    ([start, end]) =>
                        start[0] === seamLongitude && end[0] === seamLongitude,
                )
                .map(([start, end]) => [
                    Math.min(start[1], end[1]),
                    Math.max(start[1], end[1]),
                ]);
        default:
            return [];
    }
}

function seamRangesMeet(
    ranges: LatitudeRange[],
    otherRanges: LatitudeRange[],
): boolean {
    return ranges.some(([south, north]) =>
        otherRanges.some(
            ([otherSouth, otherNorth]) =>
                south === otherSouth && north === otherNorth,
        ),
    );
}

function isSamePieceOfShape(first: Feature, second: Feature): boolean {
    return (
        isEqual(first.properties, second.properties) &&
        meetAtAntimeridian(first.geometry, second.geometry)
    );
}

function meetAtAntimeridian(first: Geometry, second: Geometry): boolean {
    if (first.type.replace("Multi", "") !== second.type.replace("Multi", "")) {
        return false;
    }
    return (
        seamRangesMeet(
            getSeamLatitudeRanges(first, WORLD_EAST),
            getSeamLatitudeRanges(second, WORLD_WEST),
        ) ||
        seamRangesMeet(
            getSeamLatitudeRanges(first, WORLD_WEST),
            getSeamLatitudeRanges(second, WORLD_EAST),
        )
    );
}

function joinFeatureGroup([
    firstFeature,
    ...otherFeatures
]: Feature[]): Feature {
    if (otherFeatures.length === 0) {
        return toContinuousFeature(firstFeature);
    }
    const geometries = [firstFeature, ...otherFeatures].map(
        (feature) => feature.geometry,
    );
    if (firstFeature.geometry.type.endsWith("Polygon")) {
        return {
            ...firstFeature,
            geometry: joinPolygonal({
                type: "MultiPolygon",
                coordinates: (geometries as PolygonalGeometry[]).flatMap(
                    getPolygons,
                ),
            }),
        };
    }
    return {
        ...firstFeature,
        geometry: joinLinear({
            type: "MultiLineString",
            coordinates: (geometries as LinearGeometry[]).flatMap(getLines),
        }),
    };
}

function shiftLongitudes(
    coordinates: NestedPositions,
    degrees: number,
): NestedPositions {
    if (typeof coordinates[0] === "number") {
        const [longitude, ...otherOrdinates] = coordinates as Position;
        return [longitude + degrees, ...otherOrdinates];
    }
    return (coordinates as NestedPositions[]).map((childCoordinates) =>
        shiftLongitudes(childCoordinates, degrees),
    );
}

function shiftGeometry<GeometryType extends CoordinateGeometry>(
    geometry: GeometryType,
    degrees: number,
): GeometryType {
    return {
        ...geometry,
        coordinates: shiftLongitudes(geometry.coordinates, degrees),
    } as GeometryType;
}

function wrapPosition(position: Position): Position {
    const [longitude, ...otherOrdinates] = position;
    const wrappedLongitude =
        ((((longitude - WORLD_WEST) % FULL_TURN_DEGREES) + FULL_TURN_DEGREES) %
            FULL_TURN_DEGREES) +
        WORLD_WEST;
    return [wrappedLongitude, ...otherOrdinates];
}

function getWorldIndexes(geometry: CoordinateGeometry): number[] {
    const [west, , east] = bbox(geometry);
    const worldIndexes = [];
    for (
        let worldIndex = Math.floor((west - WORLD_WEST) / FULL_TURN_DEGREES);
        worldIndex <= Math.floor((east - WORLD_WEST) / FULL_TURN_DEGREES);
        worldIndex++
    ) {
        worldIndexes.push(worldIndex);
    }
    return worldIndexes;
}

function splitGeometry(geometry: CoordinateGeometry): CoordinateGeometry {
    switch (geometry.type) {
        case "Point":
            return {
                ...geometry,
                coordinates: wrapPosition(geometry.coordinates),
            };
        case "MultiPoint":
            return {
                ...geometry,
                coordinates: geometry.coordinates.map(wrapPosition),
            };
        case "LineString":
        case "MultiLineString":
            return splitLinear(geometry);
        case "Polygon":
        case "MultiPolygon":
            return splitPolygonal(geometry);
    }
}

function getWorldBbox(worldIndex: number): BBox {
    const offset = FULL_TURN_DEGREES * worldIndex;
    return [WORLD_WEST + offset, -90, WORLD_EAST + offset, 90];
}

function splitPolygonal(geometry: PolygonalGeometry): PolygonalGeometry {
    const pieces = getWorldIndexes(geometry).flatMap((worldIndex) => {
        const piece = intersect(
            geometry,
            bboxPolygon(getWorldBbox(worldIndex)),
        );
        if (!piece) {
            return [];
        }
        return [
            {
                ...piece,
                geometry: shiftGeometry(
                    piece.geometry,
                    -FULL_TURN_DEGREES * worldIndex,
                ),
            },
        ];
    });
    return pieces
        .slice(1)
        .reduce(
            (joinedPieces, piece) => union(joinedPieces, piece) ?? joinedPieces,
            pieces[0],
        ).geometry;
}

function splitLinear(geometry: LinearGeometry): LinearGeometry {
    const lines = getWorldIndexes(geometry).flatMap((worldIndex) => {
        const clippedGeometry = bboxClip(geometry, getWorldBbox(worldIndex))
            .geometry as LinearGeometry;
        return getLines(
            shiftGeometry(clippedGeometry, -FULL_TURN_DEGREES * worldIndex),
        ).filter((line) => line.length > 1);
    });
    if (lines.length === 1) {
        return { type: "LineString", coordinates: lines[0] };
    }
    return { type: "MultiLineString", coordinates: lines };
}

function toEasternFrame<PartCoordinates extends NestedPositions>(
    partCoordinates: PartCoordinates,
    outline: Position[],
): PartCoordinates {
    if (outline.some(([longitude]) => longitude === WORLD_WEST)) {
        return shiftLongitudes(
            partCoordinates,
            FULL_TURN_DEGREES,
        ) as PartCoordinates;
    }
    return partCoordinates;
}

function joinMatchingParts(geometry: MultiPolygon): PolygonalGeometry {
    const parts = toContinuousFeatures(
        geometry.coordinates.map((rings) => polygon(rings)),
    ).map((part) => part.geometry as PolygonalGeometry);
    if (parts.length === 1) {
        return parts[0];
    }
    return { type: "MultiPolygon", coordinates: parts.flatMap(getPolygons) };
}

function joinPolygonal(geometry: MultiPolygon): PolygonalGeometry {
    const parts = geometry.coordinates.map((rings) =>
        polygon(toEasternFrame(rings, rings[0])),
    );
    const joinedParts = parts
        .slice(1)
        .reduce<
            Feature<PolygonalGeometry>
        >((joined, part) => union(joined, part) ?? joined, parts[0]);
    return cleanCoords(joinedParts).geometry;
}

function joinLinear(geometry: MultiLineString): LinearGeometry {
    const [firstLine, ...remainingLines] = geometry.coordinates.map((line) =>
        toEasternFrame(line, line),
    );
    let joinedLine = firstLine;
    let joinableIndex = findJoinableLineIndex(joinedLine, remainingLines);
    while (joinableIndex !== -1) {
        const [joinableLine] = remainingLines.splice(joinableIndex, 1);
        joinedLine = joinLines(joinedLine, joinableLine);
        joinableIndex = findJoinableLineIndex(joinedLine, remainingLines);
    }
    if (remainingLines.length > 0) {
        return geometry;
    }
    return cleanCoords(lineString(joinedLine)).geometry;
}

function isSamePosition(first: Position, second: Position): boolean {
    return first[0] === second[0] && first[1] === second[1];
}

function findJoinableLineIndex(
    line: Position[],
    candidateLines: Position[][],
): number {
    return candidateLines.findIndex(
        (candidateLine) =>
            isSamePosition(candidateLine[0], line[line.length - 1]) ||
            isSamePosition(candidateLine[candidateLine.length - 1], line[0]),
    );
}

function joinLines(line: Position[], otherLine: Position[]): Position[] {
    if (isSamePosition(otherLine[0], line[line.length - 1])) {
        return [...line, ...otherLine.slice(1)];
    }
    return [...otherLine, ...line.slice(1)];
}

function getCoveringLongitudeRange(ranges: LongitudeRange[]): LongitudeRange {
    const sortedRanges = ranges
        .map(([west, east]): LongitudeRange => {
            const offset =
                FULL_TURN_DEGREES *
                Math.floor((west - WORLD_WEST) / FULL_TURN_DEGREES);
            return [west - offset, east - offset];
        })
        .sort(([firstWest], [secondWest]) => firstWest - secondWest);

    const mergedRanges: LongitudeRange[] = [];
    for (const [west, east] of sortedRanges) {
        const previousRange = mergedRanges[mergedRanges.length - 1];
        if (previousRange && west <= previousRange[1]) {
            previousRange[1] = Math.max(previousRange[1], east);
        } else {
            mergedRanges.push([west, east]);
        }
    }

    const lastRange = mergedRanges[mergedRanges.length - 1];
    while (
        mergedRanges.length > 1 &&
        lastRange[1] >= mergedRanges[0][0] + FULL_TURN_DEGREES
    ) {
        const [, firstEast] = mergedRanges.shift() as LongitudeRange;
        lastRange[1] = Math.max(lastRange[1], firstEast + FULL_TURN_DEGREES);
    }

    const lastIndex = mergedRanges.length - 1;
    let largestGap =
        mergedRanges[0][0] + FULL_TURN_DEGREES - mergedRanges[lastIndex][1];
    let rangeBeforeGapIndex = lastIndex;
    for (let index = 0; index < lastIndex; index++) {
        const gap = mergedRanges[index + 1][0] - mergedRanges[index][1];
        if (gap > largestGap) {
            largestGap = gap;
            rangeBeforeGapIndex = index;
        }
    }
    if (largestGap <= 0) {
        return [WORLD_WEST, WORLD_EAST];
    }

    const west =
        mergedRanges[(rangeBeforeGapIndex + 1) % mergedRanges.length][0];
    let east = mergedRanges[rangeBeforeGapIndex][1];
    if (east < west) {
        east += FULL_TURN_DEGREES;
    }
    return [west, east];
}
