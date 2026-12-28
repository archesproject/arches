import {
    booleanPointInPolygon,
    distance,
    pointOnFeature,
    pointToLineDistance,
} from "@turf/turf";

import type { Feature, Geometry, Position } from "geojson";

import type { ResourceDescriptorGeometry } from "@/arches_vue_components/components/MapComponent/types.ts";

/**
 * The full geometry behind a feature clicked on the map. A map shows a
 * feature cut to its tile and simplified for the zoom, so its geometry is
 * looked up among the resource's own: by the feature id an overlay sends
 * along, else within the clicked feature's card, else as the one closest to
 * where the clicked feature is.
 */
export function findClickedGeometry(
    descriptorGeometries: ResourceDescriptorGeometry[],
    clickedFeature: Feature,
): Geometry | null {
    const properties = clickedFeature.properties ?? {};
    const tileGeometries = properties.tileid
        ? descriptorGeometries.filter(
              (descriptorGeometry) =>
                  descriptorGeometry.tileid === properties.tileid,
          )
        : [];
    const candidates = (
        tileGeometries.length ? tileGeometries : descriptorGeometries
    ).flatMap((descriptorGeometry) => descriptorGeometry.geom.features);

    if (properties.featureid) {
        const matchingFeature = candidates.find(
            (candidate) =>
                String(candidate.id) === String(properties.featureid),
        );
        if (matchingFeature) {
            return matchingFeature.geometry;
        }
    }
    if (candidates.length <= 1) {
        return candidates[0]?.geometry ?? null;
    }

    const clickedPosition = pointOnFeature(clickedFeature).geometry.coordinates;
    let closestGeometry: Geometry | null = null;
    let closestDistance = Infinity;
    for (const candidate of candidates) {
        const candidateDistance = distanceToGeometry(
            clickedPosition,
            candidate.geometry,
        );
        if (candidateDistance < closestDistance) {
            closestDistance = candidateDistance;
            closestGeometry = candidate.geometry;
        }
    }
    return closestGeometry;
}

function distanceToGeometry(position: Position, geometry: Geometry): number {
    switch (geometry.type) {
        case "Point":
            return distance(position, geometry.coordinates);
        case "MultiPoint":
            return Math.min(
                ...geometry.coordinates.map((pointPosition) =>
                    distance(position, pointPosition),
                ),
            );
        case "LineString":
            return pointToLineDistance(position, geometry);
        case "MultiLineString":
            return Math.min(
                ...geometry.coordinates.map((lineCoordinates) =>
                    pointToLineDistance(position, {
                        type: "LineString",
                        coordinates: lineCoordinates,
                    }),
                ),
            );
        case "Polygon":
        case "MultiPolygon":
            if (booleanPointInPolygon(position, geometry)) {
                return 0;
            }
            return Math.min(
                ...(geometry.type === "Polygon"
                    ? geometry.coordinates
                    : geometry.coordinates.flat()
                ).map((ringCoordinates) =>
                    pointToLineDistance(position, {
                        type: "LineString",
                        coordinates: ringCoordinates,
                    }),
                ),
            );
        case "GeometryCollection":
            return Math.min(
                ...geometry.geometries.map((member) =>
                    distanceToGeometry(position, member),
                ),
            );
    }
}
