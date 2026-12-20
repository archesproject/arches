import json
import uuid

from django.contrib.gis.gdal import CoordTransform, SpatialReference
from django.contrib.gis.geos import GEOSGeometry, GeometryCollection
from django.db import connection

from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.utils.geo_utils import GeoUtils as ArchesGeoUtils

TILE_EXTENT_ROUNDING_TOLERANCE_METERS = 0.001
WGS84_SRID = 4326
WORLD_WEST = -180
WORLD_EAST = 180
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
            piece_buffer = piece.transform(
                settings.ANALYSIS_COORDINATE_SYSTEM_SRID, clone=True
            ).buffer(distance_meters)
            piece_buffer.transform(
                CoordTransform(
                    SpatialReference(settings.ANALYSIS_COORDINATE_SYSTEM_SRID),
                    SpatialReference(
                        f"+proj=longlat +datum=WGS84 +lon_wrap={(west + east) / 2} +no_defs"
                    ),
                )
            )
            piece_buffer.srid = WGS84_SRID
            piece_buffers.append(self.normalize_to_world(piece_buffer))
        return self._union_all(piece_buffers)

    def normalize_to_world(self, geometry):
        west, _south, east, _north = geometry.extent
        if west >= WORLD_WEST and east <= WORLD_EAST:
            return geometry

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT ST_AsHEXEWKB(ST_WrapX(ST_WrapX(%s::geometry, %s, -360), %s, 360))",
                [geometry.hexewkb.decode(), WORLD_EAST, WORLD_WEST],
            )
            return GEOSGeometry(cursor.fetchone()[0])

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
