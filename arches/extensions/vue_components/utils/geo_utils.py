import json
import math
import uuid

from django.contrib.gis.geos import GEOSGeometry, GeometryCollection, Polygon

from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.utils.geo_utils import GeoUtils as ArchesGeoUtils

TILE_EXTENT_ROUNDING_TOLERANCE_METERS = 0.001
WGS84_SRID = 4326
WORLD_WEST = -180
WORLD_EAST = 180
FULL_TURN_DEGREES = 360
WORLD = Polygon(
    (
        (WORLD_WEST, -90),
        (WORLD_WEST, 90),
        (WORLD_EAST, 90),
        (WORLD_EAST, -90),
        (WORLD_WEST, -90),
    ),
    srid=WGS84_SRID,
)
BUFFER_UNIT_FACTORS = {
    "meters": 1,
    "kilometers": 1000,
    "feet": 0.3048,
    "miles": 1609.344,
    "yards": 0.9144,
}


class GeoUtils(ArchesGeoUtils):
    def buffer_feature_collection(self, feature_collection):
        buffered_features = []

        for feature in feature_collection["features"]:
            geom = GEOSGeometry(json.dumps(feature["geometry"]), srid=WGS84_SRID)

            distance_meters = (
                feature["properties"]["buffer_distance"]
                * BUFFER_UNIT_FACTORS[feature["properties"]["buffer_units"]]
            )

            buffered_geom = self.buffer_geometry(geom, distance_meters)

            buffered_features.append(
                {
                    "type": "Feature",
                    "id": str(uuid.uuid4()),
                    "properties": feature.get("properties", {}),
                    "geometry": json.loads(buffered_geom.geojson),
                }
            )

        return {"type": "FeatureCollection", "features": buffered_features}

    def buffer_geometry(self, geometry, distance_meters):
        piece_buffers = []
        for piece in self._parts_of(self.normalize_to_world(geometry)):
            west, _south, east, _north = piece.extent
            projected_piece = piece.clone()
            projected_piece.transform(settings.ANALYSIS_COORDINATE_SYSTEM_SRID)
            piece_buffer = projected_piece.buffer(distance_meters)
            piece_buffer.transform(WGS84_SRID)
            piece_buffers.append(
                self.normalize_to_world(
                    self._unwrap_longitudes(piece_buffer, (west + east) / 2)
                )
            )
        return self._union_all(piece_buffers)

    def normalize_to_world(self, geometry):
        west, _south, east, _north = geometry.extent
        if west >= WORLD_WEST and east <= WORLD_EAST:
            return geometry

        pieces = []
        for part in self._parts_of(geometry):
            part_west, _south, part_east, _north = part.extent
            for world_index in range(
                self._world_index(part_west), self._world_index(part_east) + 1
            ):
                piece = self._map_longitudes(
                    part,
                    lambda longitude: longitude - FULL_TURN_DEGREES * world_index,
                ).intersection(WORLD)
                if not piece.empty:
                    pieces.append(piece)
        return self._union_all(pieces)

    def _world_index(self, longitude):
        return math.floor((longitude - WORLD_WEST) / FULL_TURN_DEGREES)

    def _unwrap_longitudes(self, geometry, reference_longitude):
        return self._map_longitudes(
            geometry,
            lambda longitude: longitude
            + FULL_TURN_DEGREES
            * round((reference_longitude - longitude) / FULL_TURN_DEGREES),
        )

    def _map_longitudes(self, geometry, transform_longitude):
        is_changed = False

        def walk(coordinates):
            nonlocal is_changed
            if isinstance(coordinates[0], (int, float)):
                longitude = transform_longitude(coordinates[0])
                is_changed = is_changed or longitude != coordinates[0]
                return [longitude, *coordinates[1:]]
            return [walk(child) for child in coordinates]

        coordinates = walk(geometry.coords)
        if not is_changed:
            return geometry
        return GEOSGeometry(
            json.dumps({"type": geometry.geom_type, "coordinates": coordinates}),
            srid=WGS84_SRID,
        )

    def _parts_of(self, geometry):
        if isinstance(geometry, GeometryCollection):
            return list(geometry)
        return [geometry]

    def _union_all(self, geometries):
        if len(geometries) == 1:
            return geometries[0]
        return GeometryCollection(*geometries, srid=WGS84_SRID).unary_union

    def get_resource_ids_within_extent(self, nodeid, extent_geojson):
        extent = GEOSGeometry(extent_geojson)
        extent.srid = models.GeoJSONGeometry._meta.get_field("geom").srid

        resource_ids = (
            models.GeoJSONGeometry.objects.filter(
                node_id=nodeid,
                geom__dwithin=(extent, TILE_EXTENT_ROUNDING_TOLERANCE_METERS),
            )
            .order_by("resourceinstance_id")
            .values_list("resourceinstance_id", flat=True)
            .distinct()
        )
        return [str(resource_id) for resource_id in resource_ids]
