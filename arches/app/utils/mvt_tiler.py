from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.search.search_engine_factory import SearchEngineFactory
from arches.app.utils import permission_backend
from django.core.cache import cache
from django.db import connection


class MVTTiler:
    se = SearchEngineFactory().create()
    EARTHCIRCUM = 40075016.6856
    PIXELSPERTILE = 256

    def __init__(self):
        pass

    def createTile(
        self,
        nodeid: str,
        viewable_nodegroups: list[str],
        user: any,
        zoom: int,
        x: int,
        y: int,
    ) -> bytes | None:
        try:
            node = models.Node.objects.get(
                nodeid=nodeid, nodegroup_id__in=viewable_nodegroups
            )
        except models.Node.DoesNotExist:
            return None
        search_geom_count = 0
        config = node.config
        cache_key = self.create_mvt_cache_key(node, zoom, x, y, user)
        tile = cache.get(cache_key)
        if tile is None:
            geometries = models.GeoJSONGeometry.objects.filter(node_id=nodeid)
            try:
                visible_geometries = permission_backend.filter_resource_queryset(
                    user, geometries, resourceinstance_field="resourceinstance"
                )
            except NotImplementedError:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """SELECT resourceinstanceid::text
                        FROM geojson_geometries
                        WHERE ST_Intersects(geom, TileBBox(%s, %s, %s, 3857))
                        AND nodeid = %s""",
                        [zoom, x, y, nodeid],
                    )
                    resources = [record[0] for record in cursor.fetchall()]
                is_exclusive_set, resource_ids = (
                    permission_backend.get_filtered_instances(
                        user, search_engine=self.se, resources=resources
                    )
                )
                if is_exclusive_set:
                    visible_geometries = geometries.filter(
                        resourceinstance_id__in=resource_ids
                    )
                else:
                    visible_geometries = geometries.exclude(
                        resourceinstance_id__in=resource_ids
                    )
            visible_geometries_sql, visible_geometries_params = (
                visible_geometries.query.get_compiler(
                    connection=connection, elide_empty=False
                ).as_sql()
            )
            with connection.cursor() as cursor:
                if int(zoom) <= int(config["clusterMaxZoom"]):
                    arc = self.EARTHCIRCUM / ((1 << int(zoom)) * self.PIXELSPERTILE)
                    distance = arc * float(config["clusterDistance"])
                    min_points = int(config["clusterMinPoints"])
                    distance = (
                        settings.CLUSTER_DISTANCE_MAX
                        if distance > settings.CLUSTER_DISTANCE_MAX
                        else distance
                    )

                    count_query = """
                    SELECT count(*) FROM ({visible_geometries}) AS visible_geometries
                    WHERE
                    ST_Intersects(geom, TileBBox(%s, %s, %s, 3857))
                    """.format(visible_geometries=visible_geometries_sql)

                    # get the count of matching geometries
                    cursor.execute(
                        count_query,
                        [*visible_geometries_params, zoom, x, y],
                    )
                    search_geom_count = cursor.fetchone()[0]

                    if search_geom_count >= min_points:
                        cursor.execute(
                            """WITH clusters(id, tileid, resourceinstanceid, nodeid, geom, cid)
                            AS (
                                SELECT m.*,
                                ST_ClusterDBSCAN(geom, eps := %s, minpoints := %s) over () AS cid
                                FROM (
                                    SELECT id,
                                        tileid,
                                        resourceinstanceid,
                                        nodeid,
                                        geom
                                    FROM ({visible_geometries}) AS visible_geometries
                                    WHERE
                                    ST_Intersects(geom, TileBBox(%s, %s, %s, 3857))
                                ) m
                            )
                            SELECT ST_AsMVT(
                                tile,
                                %s,
                                4096,
                                'geom',
                                'id'
                            ) FROM (
                                SELECT resourceinstanceid::text,
                                    id::bigint as id,
                                    1 as total,
                                    ST_AsMVTGeom(
                                        geom,
                                        TileBBox(%s, %s, %s, 3857)
                                    ) AS geom,
                                    '' AS extent
                                FROM clusters
                                WHERE cid is NULL
                                UNION ALL
                                SELECT NULL as resourceinstanceid,
                                    -- feature-state ids must be unique per source across tiles:
                                    -- 2^31 (above any int4 geojson_geometries.id) + lowest member id
                                    (2147483648 + min(id))::bigint as id,
                                    count(*) as total,
                                    ST_AsMVTGeom(
                                        ST_Centroid(
                                            ST_Collect(geom)
                                        ),
                                        TileBBox(%s, %s, %s, 3857)
                                    ) AS geom,
                                    ST_AsGeoJSON(
                                        ST_Extent(geom)
                                    ) AS extent
                                FROM clusters
                                WHERE cid IS NOT NULL
                                GROUP BY cid
                            ) as tile;""".format(
                                visible_geometries=visible_geometries_sql
                            ),
                            [
                                distance,
                                min_points,
                                *visible_geometries_params,
                                zoom,
                                x,
                                y,
                                nodeid,
                                zoom,
                                x,
                                y,
                                zoom,
                                x,
                                y,
                            ],
                        )
                    elif search_geom_count:
                        cursor.execute(
                            """SELECT ST_AsMVT(tile, %s, 4096, 'geom', 'id') FROM (SELECT tileid,
                                id,
                                resourceinstanceid,
                                nodeid,
                                featureid::text AS featureid,
                                ST_AsMVTGeom(
                                    geom,
                                    TileBBox(%s, %s, %s, 3857)
                                ) AS geom,
                                1 AS total
                            FROM ({visible_geometries}) AS visible_geometries
                            WHERE geom && ST_TileEnvelope(%s, %s, %s)) AS tile;""".format(
                                visible_geometries=visible_geometries_sql
                            ),
                            [
                                nodeid,
                                zoom,
                                x,
                                y,
                                *visible_geometries_params,
                                zoom,
                                x,
                                y,
                            ],
                        )
                    else:
                        tile = ""
                else:
                    cursor.execute(
                        """SELECT ST_AsMVT(tile, %s, 4096, 'geom', 'id') FROM (SELECT tileid,
                            id,
                            resourceinstanceid,
                            nodeid,
                            featureid::text AS featureid,
                            ST_AsMVTGeom(
                                geom,
                                TileBBox(%s, %s, %s, 3857)
                            ) AS geom,
                            1 AS total
                        FROM ({visible_geometries}) AS visible_geometries
                        WHERE geom && ST_TileEnvelope(%s, %s, %s)) AS tile;""".format(
                            visible_geometries=visible_geometries_sql
                        ),
                        [
                            nodeid,
                            zoom,
                            x,
                            y,
                            *visible_geometries_params,
                            zoom,
                            x,
                            y,
                        ],
                    )
                tile = bytes(cursor.fetchone()[0]) if tile is None else tile
                cache.set(cache_key, tile, settings.TILE_CACHE_TIMEOUT)
        return tile

    def create_mvt_cache_key(self, node, zoom, x, y, user):
        return f"mvt_{str(node.nodeid)}_{zoom}_{x}_{y}_{user.id}"
