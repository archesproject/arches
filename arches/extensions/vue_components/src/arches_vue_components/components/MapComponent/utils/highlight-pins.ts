import { along, area, length, pointOnFeature } from "@turf/turf";

import type {
    Geometry,
    LineString,
    MultiLineString,
    MultiPolygon,
    Polygon,
    Position,
} from "geojson";

/**
 * Where a highlighted geometry's pins go: each point of a point or
 * multipoint; the middle of a line, along its length; a point inside a
 * polygon. A multi-part line or polygon gets one pin, on its largest part,
 * so a shape made of many pieces is not buried under pins.
 */
export function getHighlightPinPositions(geometries: Geometry[]): Position[] {
    const positions = geometries.flatMap(getPinPositions);
    const seen = new Set<string>();
    return positions.filter((position) => {
        const key = position.join(",");
        if (seen.has(key)) {
            return false;
        }
        seen.add(key);
        return true;
    });
}

function getPinPositions(geometry: Geometry): Position[] {
    switch (geometry.type) {
        case "Point":
            return [geometry.coordinates];
        case "MultiPoint":
            return geometry.coordinates;
        case "LineString":
            return [getLineMidpoint(geometry)];
        case "MultiLineString":
            return getLongestLine(geometry).map(getLineMidpoint);
        case "Polygon":
            return [pointOnFeature(geometry).geometry.coordinates];
        case "MultiPolygon":
            return getLargestPolygon(geometry).map(
                (polygon) => pointOnFeature(polygon).geometry.coordinates,
            );
        case "GeometryCollection":
            return geometry.geometries.flatMap(getPinPositions);
    }
}

function getLineMidpoint(line: LineString): Position {
    return along(line, length(line) / 2).geometry.coordinates;
}

function getLongestLine(multiLine: MultiLineString): LineString[] {
    const lines = multiLine.coordinates.map(
        (coordinates): LineString => ({ type: "LineString", coordinates }),
    );
    return largest(lines, (line) => length(line));
}

function getLargestPolygon(multiPolygon: MultiPolygon): Polygon[] {
    const polygons = multiPolygon.coordinates.map(
        (coordinates): Polygon => ({ type: "Polygon", coordinates }),
    );
    return largest(polygons, (polygon) => area(polygon));
}

function largest<T>(items: T[], measure: (item: T) => number): T[] {
    let best: T | null = null;
    let bestSize = -1;
    for (const item of items) {
        const size = measure(item);
        if (size > bestSize) {
            best = item;
            bestSize = size;
        }
    }
    return best === null ? [] : [best];
}
