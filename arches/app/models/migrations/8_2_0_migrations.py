"""Squashes the core migrations added for the Arches 8.2 release.

The replaced migration files have been removed. `replaces` must stay: it lets
databases that already applied all of them mark this one as applied, and
remaps dependencies on the old names (e.g. from other packages) to this one.
"""

import json
import logging
import re

import django_migrate_sql.operations
from django.db import migrations, models
from django.db.models import F, Max

import arches.app.models.fields.database_managed_fields
from arches.app.models.utils import format_file_into_sql, get_slugified_alias_renames

# ----------------------------------------------------------------------
# 12587_move_default_value_to_node_config
# ----------------------------------------------------------------------


def _move_default_value_from_widgets_to_nodes(serialized_graph):
    nodes = serialized_graph.get("nodes", [])
    widgets = serialized_graph.get("cards_x_nodes_x_widgets", [])
    node_by_id = {node["nodeid"]: node for node in nodes}
    changed = False

    for widget in widgets:
        config = widget.get("config") or {}
        if "defaultValue" not in config:
            continue
        default_value = config["defaultValue"]
        node_id = widget.get("node_id")
        if default_value is not None and node_id in node_by_id:
            node = node_by_id[node_id]
            if node.get("config") is None:
                node["config"] = {}
            node["config"]["defaultValue"] = default_value
        del config["defaultValue"]
        changed = True

    return changed


def _move_default_value_from_nodes_to_widgets(serialized_graph):
    nodes = serialized_graph.get("nodes", [])
    widgets = serialized_graph.get("cards_x_nodes_x_widgets", [])

    widget_by_node_id = {
        widget["node_id"]: widget
        for widget in widgets
        if widget.get("source_identifier") is None
    }
    changed = False

    for node in nodes:
        config = node.get("config") or {}
        if "defaultValue" not in config:
            continue
        default_value = config["defaultValue"]
        node_id = node.get("nodeid")
        if default_value is not None and node_id in widget_by_node_id:
            widget = widget_by_node_id[node_id]
            if widget.get("config") is None:
                widget["config"] = {}
            widget["config"]["defaultValue"] = default_value
        del config["defaultValue"]
        changed = True

    return changed


def _move_default_value_update_published_graphs(apps, graph_transformer):
    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []

    queryset = PublishedGraph.objects.exclude(serialized_graph__isnull=True)
    for published_graph in queryset.iterator(chunk_size=batch_size):
        serialized_graph = published_graph.serialized_graph
        if graph_transformer(serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []

    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


def move_default_value_to_node_config(apps, schema_editor):
    schema_editor.execute("""
            UPDATE nodes
                        SET config = COALESCE(nodes.config, '{}'::jsonb)
                         || jsonb_build_object('defaultValue', w.config->'defaultValue')
            FROM cards_x_nodes_x_widgets w
            WHERE w.nodeid = nodes.nodeid
              AND w.source_identifier IS NULL
              AND w.config ? 'defaultValue'
              AND w.config->'defaultValue' != 'null'::jsonb;
        """)

    schema_editor.execute("""
            UPDATE cards_x_nodes_x_widgets
            SET config = config - 'defaultValue'
            WHERE config ? 'defaultValue';
        """)

    _move_default_value_update_published_graphs(
        apps, _move_default_value_from_widgets_to_nodes
    )


def move_default_value_to_widget_config(apps, schema_editor):
    schema_editor.execute("""
            UPDATE cards_x_nodes_x_widgets
                        SET config = COALESCE(cards_x_nodes_x_widgets.config, '{}'::jsonb)
                         || jsonb_build_object('defaultValue', n.config->'defaultValue')
            FROM nodes n
            WHERE cards_x_nodes_x_widgets.nodeid = n.nodeid
              AND cards_x_nodes_x_widgets.source_identifier IS NULL
              AND n.config ? 'defaultValue'
              AND n.config->'defaultValue' != 'null'::jsonb;
        """)

    schema_editor.execute("""
            UPDATE nodes
            SET config = config - 'defaultValue'
            WHERE config ? 'defaultValue';
        """)

    _move_default_value_update_published_graphs(
        apps, _move_default_value_from_nodes_to_widgets
    )


# ----------------------------------------------------------------------
# 12779_add_multicard_resource_descriptor
# ----------------------------------------------------------------------

FUNCTION_ID = "00b2d15a-fda0-4578-b79a-784e4138664b"


def add_multicard_resource_descriptor(apps, schema_editor):
    Function = apps.get_model("models", "Function")
    Function.objects.get_or_create(
        functionid=FUNCTION_ID,
        defaults={
            "name": "Multi-Card Resource Descriptor",
            "functiontype": "primarydescriptors",
            "description": "Configure the name, description, and map popup of a resource",
            "defaultconfig": {
                "descriptor_types": {
                    "name": {"nodegroup_id": "", "string_template": ""},
                    "map_popup": {"nodegroup_id": "", "string_template": ""},
                    "description": {"nodegroup_id": "", "string_template": ""},
                }
            },
            "modulename": "multicard_resource_descriptor.py",
            "classname": "MulticardResourceDescriptor",
            "component": "views/components/functions/multicard-resource-descriptor",
        },
    )


def remove_multicard_resource_descriptor(apps, schema_editor):
    Function = apps.get_model("models", "Function")
    Function.objects.filter(functionid=FUNCTION_ID).delete()


# ----------------------------------------------------------------------
# 12913_migrate_to_maplibre
# ----------------------------------------------------------------------

SPRITES_NODE_ID = "0e900254-4148-11e7-9902-c4b301baab9f"


GLYPHS_NODE_ID = "0e90031e-4148-11e7-a176-c4b301baab9f"


# MAPBOX_API_KEY is deprecated; hide its system settings widget.
MAPBOX_API_KEY_WIDGET_ID = "0e9007d9-4148-11e7-9354-c4b301baab9f"


# System settings card housing the MapLibre/Mapbox API related widgets.
MAPLIBRE_CARD_ID = "0e8fe699-4148-11e7-85ab-c4b301baab9f"


# Dead geocoder reference in defaults that get copied into new cards.
MAP_WIDGET_ID = "10000000-0000-0000-0000-000000000007"


MAP_REPORT_TEMPLATE_ID = "50000000-0000-0000-0000-000000000002"


# Set by 0003_40b4; points at the (now dropped) Mapbox geocoder row.
OLD_GEOCODE_PROVIDER = "10000000-0000-0000-0000-010000000000"


OLD_SPRITES_DEFAULT = "mapbox://sprites/mapbox/basic-v9"


OLD_GLYPHS_DEFAULT = "mapbox://fonts/mapbox/{fontstack}/{range}.pbf"


NEW_SPRITES_DEFAULT = "https://icons.maptoolkit.org/sprite"


NEW_GLYPHS_DEFAULT = "https://fonts.maptoolkit.org/{fontstack}/{range}.pbf"


# Streets basemap used mapbox:// tiles, unsupported by MapLibre. Swap to
# Maptoolkit's free OSM vector tiles, matching arches/db/dml/db_data.sql.
OLD_MAPBOX_STREETS_SOURCE = json.loads(
    '{"url":"mapbox://mapbox.mapbox-streets-v8","type":"vector"}'
)


# Satellite basemap also used mapbox:// tiles; remove rather than replace.
OLD_MAPBOX_SATELLITE_SOURCE = json.loads(
    '{"url":"mapbox://mapbox.satellite","type":"raster","tileSize":256}'
)


OLD_SATELLITE_LAYERDEFS = json.loads(
    '[{"id":"satellite","type":"raster","source":"mapbox-satellite","source-layer":"mapbox_satellite_full"}]'
)


NEW_MAP_SOURCES = json.loads(
    '{"mtk":{"type":"vector","url":"https://tiles.maptoolkit.org/mtk.json","maxzoom":15,"attribution":"\\u00a9 <a href=\\"https://www.maptoolkit.com/copyright/\\" target=\\"_blank\\">Maptoolkit</a> \\u00a9 <a href=\\"https://www.openstreetmap.org/copyright\\" target=\\"_blank\\">OpenStreetMap</a> contributors"},"naturalearth":{"type":"raster","url":"https://tiles.maptoolkit.org/naturalearth.json"},"bathymetry_vector":{"type":"vector","url":"https://tiles.maptoolkit.org/bathymetry.json","maxzoom":12},"rgb-tiles-blur-min":{"type":"raster-dem","url":"https://tiles.maptoolkit.org/terrainrgb.json","maxzoom":15,"encoding":"terrarium","tileSize":2048},"rgb-tiles-blur-med":{"type":"raster-dem","url":"https://tiles.maptoolkit.org/terrainrgb.json","maxzoom":15,"encoding":"terrarium","tileSize":4096},"rgb-tiles-blur-max":{"type":"raster-dem","url":"https://tiles.maptoolkit.org/terrainrgb.json","maxzoom":15,"encoding":"terrarium","tileSize":8192}}'
)


NEW_STREETS_LAYERDEFS = json.loads(
    '[{"id":"background","type":"background","minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"background-color":["interpolate",["linear"],["zoom"],11,"hsla(120, 11%, 95%, 1)",14,"hsla(120, 0%, 95%, 1)"]}},{"id":"naturalearth","source":"naturalearth","type":"raster","minzoom":0,"maxzoom":5,"layout":{"visibility":"visible"},"paint":{"raster-opacity":["interpolate",["linear"],["zoom"],3,0.8,5,0.1],"raster-saturation":["interpolate",["linear"],["zoom"],2,-0.36,7,0.14],"raster-brightness-min":0.1,"raster-brightness-max":1,"raster-hue-rotate":25}},{"id":"water_ocean","source":"mtk","source-layer":"water","type":"fill","filter":["==",["get","type"],"ocean"],"minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(190, 50%, 85%, 1)"}},{"id":"nature_landuse","source":"mtk","source-layer":"landuse","type":"fill","minzoom":5,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":["interpolate",["exponential",1.5],["zoom"],4,["match",["get","type"],"quarry","hsla(63.75, 0%, 93%, 0)",["park","cemetery"],"hsla(120, 19%, 93%, 0)","parking","hsla(86.25, 34%, 90%, 0)",["school","hospital"],"hsla(75, 39%, 97%, 0)","pitch","hsla(176.25, 34%, 90%, 0)","flowerbed","hsla(86.25, 54%, 97%, 0)","hsla(75, 0%, 92%, 0)"],5,["match",["get","type"],"quarry","hsla(63.75, 0%, 93%, 1)",["park","cemetery"],"hsla(120, 19%, 93%, 1)","parking","hsla(86.25, 34%, 90%, 1)",["school","hospital"],"hsla(75, 39%, 97%, 1)","pitch","hsla(176.25, 34%, 90%, 1)","flowerbed","hsla(86.25, 54%, 97%, 1)","hsla(75, 0%, 92%, 1)"],14.5,["match",["get","type"],"quarry","hsla(63.75, 0%, 90%, 1)",["park","cemetery"],"hsla(120, 19%, 90%, 1)","parking","hsla(86.25, 34%, 87%, 1)",["school","hospital"],"hsla(75, 39%, 94%, 1)","pitch","hsla(176.25, 34%, 87%, 1)","flowerbed","hsla(86.25, 54%, 94%, 1)","hsla(75, 0%, 97%, 1)"]]}},{"id":"nature_pedestrian","source":"mtk","source-layer":"road","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["in",["get","subtype"],["literal",["pedestrian","platform"]]],["!",["has","indoor"]]],"minzoom":11,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":["interpolate",["exponential",1.5],["zoom"],5,"hsla(75, 39%, 94%, 1)",14.5,"hsla(75, 39%, 92%, 1)"]}},{"id":"nature_natural","source":"mtk","source-layer":"natural","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["!",["in",["get","type"],["literal",["land","protected_area","national_park","aboriginal_lands","military"]]]]],"minzoom":4,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-antialias":false,"fill-color":["interpolate",["linear"],["zoom"],4,["match",["get","type"],"wood","hsla(131.25, 14%, 85%, 0)","farmland","hsla(97.5, 34%, 90%, 0)",["wetland","tidalflat"],"hsla(142.25, 19%, 90%, 0)","rock","hsla(108.75, 0%, 93%, 0)","sand","hsla(75, 39%, 90%, 0)","scrub","hsla(125.63, 14%, 85%, 0)","fell","hsla(108.75, 24%, 87%, 0)","ice","hsla(221.25, 44%, 98%, 0)","salt_desert","hsla(221.25, 29%, 98%, 0)","hsla(120, 24%, 90%, 0)"],5,["match",["get","type"],"wood","hsla(131.25, 14%, 85%, 1)","farmland","hsla(97.5, 34%, 90%, 1)",["wetland","tidalflat"],"hsla(142.25, 19%, 90%, 1)","rock","hsla(108.75, 0%, 93%, 1)","sand","hsla(75, 39%, 90%, 1)","scrub","hsla(125.63, 14%, 85%, 1)","fell","hsla(108.75, 24%, 87%, 1)","ice","hsla(221.25, 44%, 98%, 1)","salt_desert","hsla(221.25, 29%, 98%, 1)","hsla(120, 24%, 90%, 1)"],12,["match",["get","type"],"wood","hsla(131.25, 14%, 82%, 1)","farmland","hsla(97.5, 34%, 87%, 1)",["wetland","tidalflat"],"hsla(142.25, 19%, 87%, 1)","rock","hsla(108.75, 0%, 90%, 1)","sand","hsla(75, 39%, 87%, 1)","scrub","hsla(125.63, 14%, 82%, 1)","fell","hsla(108.75, 24%, 84%, 1)","ice","hsla(221.25, 44%, 95%, 1)","salt_desert","hsla(221.25, 29%, 95%, 1)","hsla(120, 24%, 87%, 1)"]]}},{"id":"water_lagoon","source":"mtk","source-layer":"water","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["in",["get","type"],["literal",["harbour","lagoon"]]]],"minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(190, 50%, 80%, 0.7)"}},{"id":"relief_ambient_occlusion_blur_min_hillshade","type":"hillshade","paint":{"hillshade-exaggeration":["interpolate",["linear"],["zoom"],5,0.2,16,0.3],"hillshade-shadow-color":"hsla(203, 0%, 0%, 0.3)","hillshade-accent-color":"hsla(203, 0%, 0%, 0)","hillshade-highlight-color":"hsla(44, 100%, 85%, 0)"},"layout":{"visibility":"visible"},"source":"rgb-tiles-blur-min","maxzoom":22,"minzoom":0},{"id":"relief_ambient_occlusion_blur_med_hillshade","type":"hillshade","paint":{"hillshade-exaggeration":["interpolate",["linear"],["zoom"],5,0.2,16,0.3],"hillshade-shadow-color":"hsla(203, 0%, 30%, 0.3)","hillshade-accent-color":"hsla(203, 0%, 0%, 0)","hillshade-highlight-color":"hsla(44, 100%, 85%, 0)"},"layout":{"visibility":"visible"},"source":"rgb-tiles-blur-med","maxzoom":22,"minzoom":0},{"id":"relief_ambient_occlusion_blur_max_hillshade","type":"hillshade","paint":{"hillshade-exaggeration":["interpolate",["linear"],["zoom"],5,0.2,16,0.3],"hillshade-shadow-color":"hsla(203, 0%, 60%, 0.3)","hillshade-accent-color":"hsla(203, 0%, 0%, 0)","hillshade-highlight-color":"hsla(44, 100%, 85%, 0)"},"layout":{"visibility":"visible"},"source":"rgb-tiles-blur-max","maxzoom":22,"minzoom":0},{"id":"water_waterway","source":"mtk","source-layer":"water","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["!=",["get","crossing"],"tunnel"],["!=",["get","intermittent"],1]],"minzoom":0,"maxzoom":22,"layout":{"line-cap":"round","visibility":"visible"},"paint":{"line-color":"hsla(201.25, 55%, 75%, 1)","line-width":["interpolate",["exponential",1.2],["zoom"],3,["match",["get","type"],"river",1,["stream","canal"],0.5,0.33],19,["match",["get","type"],"river",6,["stream","canal"],3,1.98]]}},{"id":"border_protected_area_band","source":"mtk","source-layer":"natural","type":"line","filter":["in",["get","type"],["literal",["national_park","aboriginal_lands"]]],"minzoom":4,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-opacity":["interpolate",["exponential",0.9],["zoom"],8,0,10,0.2],"line-color":["interpolate",["exponential",0.9],["zoom"],8,["match",["get","type"],"aboriginal_lands","hsla(95.5, 35%, 48%, 1)","military","hsla(45, 5%, 65%, 1)","hsla(-180, 15%, 40%, 1)"],10,["match",["get","type"],"aboriginal_lands","hsla(95.5, 65%, 48%, 1)","military","hsla(45, 35%, 65%, 1)","hsla(-180, 45%, 40%, 1)"]],"line-width":["interpolate",["exponential",0.9],["zoom"],3,["match",["get","type"],"national_park",1,0.66],19,["match",["get","type"],"national_park",6,3.96]],"line-offset":["interpolate",["exponential",0.9],["zoom"],3,["match",["get","type"],"national_park",0.5,0.33],19,["match",["get","type"],"national_park",3,1.98]]}},{"id":"water_intermittent","source":"mtk","source-layer":"water","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["==",["get","intermittent"],1]],"minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(190, 50%, 96%, 1)"}},{"id":"water_intermittent_outline","source":"mtk","source-layer":"water","type":"line","filter":["==",["get","intermittent"],1],"minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":"hsla(201.25, 55%, 75%, 1)","line-width":["interpolate",["exponential",1.2],["zoom"],3,["match",["get","type"],"river",1,["lake","stream","canal"],0.5,0.33],19,["match",["get","type"],"river",6,["lake","stream","canal"],3,1.98]],"line-dasharray":[3,3]}},{"id":"water_inland","source":"mtk","source-layer":"water","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["!=",["get","intermittent"],1],["!",["in",["get","type"],["literal",["ocean","harbour","lagoon"]]]]],"minzoom":0,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(190, 50%, 80%, 1)"}},{"id":"water_bathymetry_vector","type":"fill","paint":{"fill-color":["match",["get","depth"],2,"hsla(190, 50%, 84%, 1)",5,"hsla(190, 50%, 82%, 1)",10,"hsla(190, 50%, 80%, 1)",15,"hsla(190, 50%, 78%, 1)",20,"hsla(190, 50%, 76%, 1)",25,"hsla(190, 50%, 74%, 1)",50,"hsla(190, 50%, 72%, 1)",100,"hsla(190, 50%, 70%, 1)",250,"hsla(190, 50%, 68%, 1)",500,"hsla(190, 50%, 66%, 1)",1000,"hsla(190, 50%, 64%, 1)",5000,"hsla(190, 50%, 62%, 1)","hsla(190, 50%, 60%, 1)"]},"layout":{"visibility":"visible","fill-sort-key":["get","depth"]},"source":"bathymetry_vector","maxzoom":22,"minzoom":0,"source-layer":"bathymetry"},{"id":"border_admin_band_province","source":"mtk","source-layer":"admin","type":"line","filter":["all",["in",["get","admin_level"],["literal",[4,3]]],["==",["get","disputed"],0],["==",["get","maritime"],0]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-opacity":["interpolate",["exponential",0.9],["zoom"],10,0.6,13,0.5],"line-color":"hsla(0, 0%, 93%, 1)","line-width":["interpolate",["exponential",0.9],["zoom"],4,1.98,19,7.92],"line-blur":["interpolate",["exponential",0.9],["zoom"],4,0.4,19,1.58]}},{"id":"border_admin_band_country","source":"mtk","source-layer":"admin","type":"line","filter":["all",["==",["get","admin_level"],2],["==",["get","disputed"],0],["==",["get","maritime"],0]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-opacity":["interpolate",["exponential",0.9],["zoom"],10,0.6,13,0.5],"line-color":"hsla(0, 0%, 93%, 1)","line-width":["interpolate",["exponential",0.9],["zoom"],4,3,19,12],"line-blur":["interpolate",["exponential",0.9],["zoom"],4,0.6,19,2.4]}},{"id":"border_admin_band_disputed","source":"mtk","source-layer":"admin","type":"line","filter":["all",["==",["get","admin_level"],2],["==",["get","disputed"],1],["==",["get","maritime"],0]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-opacity":["interpolate",["exponential",0.9],["zoom"],10,0.6,13,0.5],"line-color":"hsla(0, 0%, 93%, 1)","line-width":["interpolate",["exponential",0.9],["zoom"],4,3,19,12],"line-blur":["interpolate",["exponential",0.9],["zoom"],4,0.6,19,2.4]}},{"id":"border_protected_area","source":"mtk","source-layer":"natural","type":"line","filter":["in",["get","type"],["literal",["national_park","aboriginal_lands"]]],"minzoom":4,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["exponential",0.9],["zoom"],8,["match",["get","type"],"aboriginal_lands","hsla(95.5, 35%, 48%, 0.5)","military","hsla(45, 5%, 65%, 0.5)","hsla(-180, 15%, 40%, 0.5)"],10,["match",["get","type"],"aboriginal_lands","hsla(95.5, 65%, 48%, 0.6)","military","hsla(45, 35%, 65%, 0.5)","hsla(-180, 45%, 40%, 0.6)"]],"line-width":["interpolate",["exponential",0.9],["zoom"],3,["match",["get","type"],"national_park",0.25,0.17],19,["match",["get","type"],"national_park",1.5,0.99]]}},{"id":"border_admin_province","source":"mtk","source-layer":"admin","type":"line","filter":["all",["in",["get","admin_level"],["literal",[4,3]]],["==",["get","disputed"],0],["==",["get","maritime"],0]],"minzoom":0,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-dasharray":[1,0],"line-color":"hsla(0, 0%, 65%, 1)","line-width":["interpolate",["exponential",0.9],["zoom"],3,0.33,19,1.98]}},{"id":"border_admin_country","source":"mtk","source-layer":"admin","type":"line","filter":["all",["==",["get","admin_level"],2],["==",["get","disputed"],0],["==",["get","maritime"],0]],"minzoom":0,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-dasharray":[1,0],"line-color":"hsla(0, 0%, 55%, 1)","line-width":["interpolate",["exponential",0.9],["zoom"],3,0.5,19,3]}},{"id":"border_admin_disputed","source":"mtk","source-layer":"admin","type":"line","filter":["all",["==",["get","admin_level"],2],["==",["get","disputed"],1],["==",["get","maritime"],0]],"minzoom":0,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-color":"hsla(0, 0%, 55%, 1)","line-dasharray":[1,3],"line-width":["interpolate",["exponential",0.9],["zoom"],3,0.5,19,3]}},{"id":"road_walls_area_shadow","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"Polygon"],["==",["get","type"],"citywalls"]],"minzoom":15,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,0.11,19,17.96],"line-opacity":["interpolate",["exponential",1.6],["zoom"],15,0,17,0.3],"line-color":"hsla(45, 20%, 40%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.24,19,16.68]}},{"id":"road_walls_shadow","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["citywalls","pier"]]]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-opacity":["interpolate",["exponential",1.6],["zoom"],15,0,17,0.3],"line-color":"hsla(45, 20%, 40%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.24,19,16.68],"line-blur":["interpolate",["exponential",1.6],["zoom"],6,0.11,19,17.96],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,0.7,19,4.3]}},{"id":"building_shadow","source":"mtk","source-layer":"building","type":"line","filter":["!=",["get","building"],"roof"],"minzoom":15,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,0.11,19,17.96],"line-opacity":["interpolate",["exponential",1.6],["zoom"],15,0,17,0.3],"line-color":"hsla(45, 20%, 40%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.24,19,16.68]}},{"id":"road_walls_base","source":"mtk","source-layer":"road","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["==",["get","type"],"citywalls"]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(75, 0%, 97%, 1)"}},{"id":"building_base","source":"mtk","source-layer":"building","type":"fill","filter":["!=",["get","building"],"roof"],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(75, 0%, 97%, 1)"}},{"id":"road_minor_blur","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["raceway","minor","service","track"]]],["!",["has","crossing"]]],"minzoom":12,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.28,0.16],19,["match",["get","type"],"minor",18.55,10.5]],"line-opacity":0.5,"line-color":["interpolate",["linear"],["zoom"],12,"hsla(22, 75%, 98%, 1)",14,["match",["get","type"],["raceway","minor","service"],"hsla(22, 75%, 81%, 1)","hsla(22, 75%, 98%, 1)"]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.95,0.54],19,["match",["get","type"],"minor",61.82,34.99]]}},{"id":"road_major_blur","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],["!",["has","crossing"]]],"minzoom":12,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.28,["match",["get","type"],"tertiary",0.37,"secondary",0.4,"primary",0.42,"trunk",0.48,0.54]],19,["case",["==",["get","ramp"],1],18.55,["match",["get","type"],"tertiary",23.79,"secondary",25.89,"primary",27.64,"trunk",31.14,34.99]]],"line-opacity":0.5,"line-color":["interpolate",["linear"],["zoom"],12,"hsla(22, 75%, 98%, 1)",14,"hsla(22, 75%, 81%, 1)"],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.95,["match",["get","type"],"tertiary",1.22,"secondary",1.33,"primary",1.42,"trunk",1.6,1.79]],19,["case",["==",["get","ramp"],1],61.82,["match",["get","type"],"tertiary",79.32,"secondary",86.31,"primary",92.15,"trunk",103.81,116.64]]]}},{"id":"road_minor_blur_tunnel","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["raceway","minor","service","track"]]],["==",["get","crossing"],"tunnel"]],"minzoom":11,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.28,0.16],19,["match",["get","type"],"minor",18.55,10.5]],"line-opacity":0.5,"line-color":"hsla(22, 75%, 98%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.95,0.54],19,["match",["get","type"],"minor",61.82,34.99]]}},{"id":"road_major_blur_tunnel","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],["==",["get","crossing"],"tunnel"]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.28,["match",["get","type"],"tertiary",0.37,"secondary",0.4,"primary",0.42,"trunk",0.48,0.54]],19,["case",["==",["get","ramp"],1],18.55,["match",["get","type"],"tertiary",23.79,"secondary",25.89,"primary",27.64,"trunk",31.14,34.99]]],"line-opacity":0.5,"line-color":"hsla(22, 75%, 98%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.95,["match",["get","type"],"tertiary",1.22,"secondary",1.33,"primary",1.42,"trunk",1.6,1.79]],19,["case",["==",["get","ramp"],1],61.82,["match",["get","type"],"tertiary",79.32,"secondary",86.31,"primary",92.15,"trunk",103.81,116.64]]]}},{"id":"road_minor_casing_tunnel","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["raceway","minor","track"]]],["has","crossing"],["==",["get","crossing"],"tunnel"]],"minzoom":11,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],11,"hsla(22, 50%, 48%, 0.2)",14,"hsla(22, 50%, 48%, 0.7)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.47,0.27],19,["match",["get","type"],"minor",30.91,17.5]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,0.67,19,1.25]}},{"id":"road_major_casing_tunnel","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],["has","crossing"],["==",["get","crossing"],"tunnel"]],"minzoom":5,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],10,"hsla(22, 50%, 48%, 0.2)",13,"hsla(22, 50%, 48%, 0.7)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.47,["match",["get","type"],"tertiary",0.61,"secondary",0.66,"primary",0.71,"trunk",0.8,0.9]],19,["case",["==",["get","ramp"],1],30.91,["match",["get","type"],"tertiary",39.66,"secondary",43.16,"primary",46.07,"trunk",51.9,58.32]]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,0.71,19,1.33]}},{"id":"road_rail_tunnel","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","type"],"railway"],["==",["get","crossing"],"tunnel"]],"minzoom":6,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],6,"hsla(202, 80%, 68%, 1)",14,["case",["has","service"],"hsla(202, 60%, 48%, 0)",["in",["get","subtype"],["literal",["subway","funicular"]]],"hsla(202, 80%, 48%, 0)","hsla(202, 80%, 48%, 1)"],15,["case",["in",["get","subtype"],["literal",["tram","miniature","monorail","preserved"]]],"hsla(202, 80%, 48%, 0)",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"],16,["case",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"]],"line-width":["interpolate",["exponential",1.2],["zoom"],6,["case",["any",["has","service"],["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]]],0.19,0.38],19,3.63],"line-dasharray":[4,3]}},{"id":"road_walls_casing","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["citywalls","pier"]]]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":"hsla(45, 5%, 77%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.62,19,1.15],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,0.27,19,17.5]}},{"id":"road_walls","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["citywalls","pier"]]]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":"hsla(45, 18%, 92%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.27,19,17.5]}},{"id":"road_walls_area","source":"mtk","source-layer":"road","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["in",["get","type"],["literal",["citywalls","pier","dam"]]]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(45, 18%, 92%, 0.5)","fill-outline-color":"hsla(45, 5%, 77%, 0.5)"}},{"id":"road_minor_casing","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["!=",["get","subtype"],"pedestrian"],["in",["get","type"],["literal",["track","service","raceway","minor"]]],["!",["has","crossing"]]],"minzoom":13,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],13,"hsla(22, 50%, 98%, 0)",15,"hsla(22, 50%, 98%, 0.3)",16,"hsla(22, 50%, 48%, 1)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.47,0.27],19,["match",["get","type"],"minor",30.91,17.5]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,0.67,19,1.25]}},{"id":"road_major_casing","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],["!",["has","crossing"]]],"minzoom":5,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],5,"hsla(22, 50%, 98%, 0.3)",9,["match",["get","type"],"motorway","hsla(22, 50%, 98%, 1)",["trunk","primary"],"hsla(22, 50%, 98%, 0.7)","hsla(22, 50%, 98%, 0)"],10,["match",["get","type"],["motorway","trunk","primary"],"hsla(22, 50%, 98%, 1)","hsla(22, 50%, 98%, 0)"],13,["case",["any",["==",["get","ramp"],1],["in",["get","type"],["literal",["secondary","tertiary"]]]],"hsla(22, 50%, 98%, 1)","hsla(22, 50%, 98%, 1)"],16,"hsla(22, 50%, 48%, 1)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.47,["match",["get","type"],"tertiary",0.61,"secondary",0.66,"primary",0.71,"trunk",0.8,0.9]],19,["case",["==",["get","ramp"],1],30.91,["match",["get","type"],"tertiary",39.66,"secondary",43.16,"primary",46.07,"trunk",51.9,58.32]]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,0.71,19,1.33]}},{"id":"road_ferry","type":"line","source":"mtk","source-layer":"road","minzoom":4,"maxzoom":22,"filter":["match",["get","type"],["ferry"],true,false],"layout":{"line-join":"round","visibility":"visible"},"paint":{"line-color":"hsla(359, 75%, 98%, 1)","line-dasharray":[2,3],"line-width":["interpolate",["exponential",1.2],["zoom"],6,0.38,19,4.61]}},{"id":"road_light","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["minor","service","track","raceway","aeroway"]]],["!",["has","crossing"]]],"minzoom":10,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],10,"hsla(359, 75%, 98%, 0)",11,["case",["==",["get","subtype"],"runway"],"hsla(359, 75%, 98%, 1)","hsla(359, 75%, 98%, 0)"],12,["case",["in",["get","subtype"],["literal",["pedestrian","living_street"]]],"hsla(202, 20%, 88%, 1)",["in",["get","type"],["literal",["minor","service","raceway","aeroway"]]],"hsla(359, 75%, 98%, 1)","hsla(359, 75%, 98%, 0.7)"]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["any",["==",["get","type"],"minor"],["==",["get","subtype"],"runway"]],0.47,0.27],19,["case",["any",["==",["get","type"],"minor"],["==",["get","subtype"],"runway"]],30.91,17.5]]}},{"id":"road_medium","source":"mtk","source-layer":"road","type":"line","filter":["all",["any",["in",["get","type"],["literal",["tertiary","secondary"]]],["==",["get","ramp"],1]],["!",["has","crossing"]]],"minzoom":9,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["linear"],["zoom"],16,0,19,["case",["==",["get","ramp"],1],0,["match",["get","type"],"tertiary",0,0]]],"line-color":["interpolate",["linear"],["zoom"],9,"hsla(359, 75%, 78%, 0)",9.5,["match",["get","type"],"secondary","hsla(45, 75%, 78%, 1)","hsla(359, 75%, 78%, 0)"],10.5,"hsla(45, 75%, 78%, 1)"],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.47,["match",["get","type"],"tertiary",0.61,0.66]],19,["case",["==",["get","ramp"],1],30.91,["match",["get","type"],"tertiary",39.66,43.16]]]}},{"id":"road_dark","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["motorway","trunk","primary"]]],["!=",["get","ramp"],1],["!",["has","crossing"]]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["linear"],["zoom"],16,0,19,["match",["get","type"],"primary",0,"trunk",0,0]],"line-color":["interpolate",["linear"],["zoom"],4,"hsla(359, 75%, 63%, 0)",6,["match",["get","type"],["primary","trunk"],"hsla(359, 75%, 63%, 0)","hsla(22, 75%, 63%, 1)"],7.5,"hsla(22, 75%, 63%, 1)"],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"primary",0.71,"trunk",0.8,0.9],19,["match",["get","type"],"primary",46.07,"trunk",51.9,58.32]]}},{"id":"road_rail","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","type"],"railway"],["!",["has","crossing"]]],"minzoom":6,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],6,"hsla(202, 80%, 68%, 1)",14,["case",["has","service"],"hsla(202, 60%, 48%, 0)",["in",["get","subtype"],["literal",["subway","funicular"]]],"hsla(202, 80%, 48%, 0)","hsla(202, 80%, 48%, 1)"],15,["case",["in",["get","subtype"],["literal",["tram","miniature","monorail","preserved"]]],"hsla(202, 80%, 48%, 0)",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"],16,["case",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"]],"line-width":["interpolate",["exponential",1.2],["zoom"],6,["case",["any",["has","service"],["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]]],0.19,0.38],19,3.63]}},{"id":"road_rail_hatching","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","type"],"railway"],["!",["has","crossing"]]],"minzoom":15,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],15,["case",["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]],"hsla(202, 60%, 48%, 0)",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"],16,["case",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"]],"line-dasharray":[0.1,8],"line-width":["interpolate",["exponential",1.2],["zoom"],6,["case",["any",["has","service"],["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]]],0.75,1.51],19,14.52]}},{"id":"road_bridge","source":"mtk","source-layer":"road","type":"fill","filter":["all",["==",["geometry-type"],"Polygon"],["==",["get","type"],"bridge"]],"minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":"hsla(45, 18%, 92%, 0.5)","fill-outline-color":"hsla(45, 5%, 77%, 0.5)"}},{"id":"building_multicolored","source":"mtk","source-layer":"building","type":"fill","minzoom":13,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-color":["case",["has","colour_index"],["interpolate",["linear"],["get","colour_index"],0,"hsla(45, 37%, 88%, 0.5)",5,"hsla(45, 18%, 92%, 0.5)",10,"hsla(45, 22%, 85%, 0.5)"],"hsla(45, 18%, 92%, 0.5)"],"fill-outline-color":"hsla(45, 5%, 77%, 0.5)"}},{"id":"building_3D_multicolored","source":"mtk","source-layer":"building","type":"fill-extrusion","filter":["==","extrude",true],"minzoom":14,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"fill-extrusion-base":["get","min_height"],"fill-extrusion-color":["case",["has","colour_index"],["interpolate",["linear"],["get","colour_index"],0,"hsla(45, 37%, 88%, 1)",5,"hsla(45, 18%, 92%, 1)",10,"hsla(45, 22%, 85%, 1)"],"hsla(45, 22%, 85%, 1)"],"fill-extrusion-height":["get","height"],"fill-extrusion-opacity":["interpolate",["linear"],["zoom"],14,0.2,14.5,0.5],"fill-extrusion-vertical-gradient":true}},{"id":"road_minor_blur_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","crossing"],"bridge"],["in",["get","type"],["literal",["minor","raceway","service","track"]]],["==",["geometry-type"],"LineString"]],"minzoom":12,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.28,0.16],19,["match",["get","type"],"minor",18.55,10.5]],"line-opacity":0.7,"line-color":"hsla(22, 75%, 38%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.95,0.54],19,["match",["get","type"],"minor",61.82,34.99]]}},{"id":"road_major_blur_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","crossing"],"bridge"],["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]]],"minzoom":10,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.28,["match",["get","type"],"tertiary",0.37,"secondary",0.4,"primary",0.42,"trunk",0.48,0.54]],19,["case",["==",["get","ramp"],1],18.55,["match",["get","type"],"tertiary",23.79,"secondary",25.89,"primary",27.64,"trunk",31.14,34.99]]],"line-opacity":0.7,"line-color":"hsla(22, 75%, 38%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.95,["match",["get","type"],"tertiary",1.22,"secondary",1.33,"primary",1.42,"trunk",1.6,1.79]],19,["case",["==",["get","ramp"],1],61.82,["match",["get","type"],"tertiary",79.32,"secondary",86.31,"primary",92.15,"trunk",103.81,116.64]]]}},{"id":"road_rail_blur_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","crossing"],"bridge"],["==",["get","type"],"railway"]],"minzoom":10,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["exponential",1.6],["zoom"],6,0.23,19,26.94],"line-opacity":0.5,"line-color":"hsla(22, 75%, 38%, 1)","line-width":["interpolate",["exponential",1.6],["zoom"],6,0.63,19,32.83]}},{"id":"road_minor_casing_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["!=",["get","subtype"],"pedestrian"],["in",["get","type"],["literal",["track","service","raceway","minor"]]],["==",["get","crossing"],"bridge"]],"minzoom":13,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],13,"hsla(22, 50%, 98%, 0)",15,"hsla(22, 50%, 98%, 0.3)",16,"hsla(22, 50%, 48%, 1)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.47,0.27],19,["match",["get","type"],"minor",30.91,17.5]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"minor",0.67,0.62],19,["match",["get","type"],"minor",1.25,1.15]]}},{"id":"road_major_casing_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],["==",["get","crossing"],"bridge"]],"minzoom":5,"maxzoom":22,"layout":{"line-cap":"butt","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],7,"hsla(22, 50%, 98%, 0.3)",9,["match",["get","type"],"motorway","hsla(22, 50%, 98%, 1)",["trunk","primary"],"hsla(22, 50%, 98%, 0.7)","hsla(22, 50%, 98%, 0)"],10,["match",["get","type"],["motorway","trunk","primary"],"hsla(22, 50%, 98%, 1)","hsla(22, 50%, 98%, 0)"],13,["case",["any",["==",["get","ramp"],1],["in",["get","type"],["literal",["secondary","tertiary"]]]],"hsla(22, 50%, 98%, 1)","hsla(22, 50%, 98%, 1)"],16,"hsla(22, 50%, 48%, 1)"],"line-gap-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.47,["match",["get","type"],"tertiary",0.61,"secondary",0.66,"primary",0.71,"trunk",0.8,0.9]],19,["case",["==",["get","ramp"],1],30.91,["match",["get","type"],"tertiary",39.66,"secondary",43.16,"primary",46.07,"trunk",51.9,58.32]]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.67,["match",["get","type"],"tertiary",0.7,"secondary",0.71,"primary",0.71,"trunk",0.72,0.74]],19,["case",["==",["get","ramp"],1],1.25,["match",["get","type"],"tertiary",1.3,"secondary",1.32,"primary",1.33,"trunk",1.36,1.38]]]}},{"id":"road_light_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["geometry-type"],"LineString"],["in",["get","type"],["literal",["minor","service","track","raceway","aeroway"]]],["==",["get","crossing"],"bridge"]],"minzoom":10,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],10,"hsla(359, 75%, 98%, 0)",11,["case",["==",["get","subtype"],"runway"],"hsla(359, 75%, 98%, 1)","hsla(359, 75%, 98%, 0)"],12,["case",["in",["get","subtype"],["literal",["pedestrian","living_street"]]],"hsla(202, 100%, 88%, 1)",["in",["get","type"],["literal",["minor","service","raceway","aeroway"]]],"hsla(359, 75%, 98%, 1)","hsla(359, 75%, 98%, 0.7)"]],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["any",["==",["get","type"],"minor"],["==",["get","subtype"],"runway"]],0.47,0.27],19,["case",["any",["==",["get","type"],"minor"],["==",["get","subtype"],"runway"]],30.91,17.5]]}},{"id":"road_medium_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["any",["in",["get","type"],["literal",["tertiary","secondary"]]],["==",["get","ramp"],1]],["==",["get","crossing"],"bridge"]],"minzoom":9,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["linear"],["zoom"],16,0,19,["case",["==",["get","ramp"],1],0,["match",["get","type"],"tertiary",0,0]]],"line-color":["interpolate",["linear"],["zoom"],9,"hsla(359, 75%, 78%, 0)",9.5,["match",["get","type"],"secondary","hsla(45, 75%, 78%, 1)","hsla(359, 75%, 78%, 0)"],10.5,"hsla(45, 75%, 78%, 1)"],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["case",["==",["get","ramp"],1],0.47,["match",["get","type"],"tertiary",0.61,0.66]],19,["case",["==",["get","ramp"],1],30.91,["match",["get","type"],"tertiary",39.66,43.16]]]}},{"id":"road_dark_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["in",["get","type"],["literal",["motorway","trunk","primary"]]],["!=",["get","ramp"],1],["==",["get","crossing"],"bridge"]],"minzoom":4,"maxzoom":22,"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"paint":{"line-blur":["interpolate",["linear"],["zoom"],16,0,19,["match",["get","type"],"primary",0,"trunk",0,0]],"line-color":["interpolate",["linear"],["zoom"],4,"hsla(359, 75%, 63%, 0)",6,["match",["get","type"],["primary","trunk"],"hsla(359, 75%, 63%, 0)","hsla(22, 75%, 63%, 1)"],7.5,"hsla(22, 75%, 63%, 1)"],"line-width":["interpolate",["exponential",1.6],["zoom"],6,["match",["get","type"],"primary",0.71,"trunk",0.8,0.9],19,["match",["get","type"],"primary",46.07,"trunk",51.9,58.32]]}},{"id":"road_rail_bridge","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","type"],"railway"],["==",["get","crossing"],"bridge"]],"minzoom":6,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],6,"hsla(202, 80%, 68%, 1)",14,["case",["has","service"],"hsla(202, 60%, 48%, 0)",["in",["get","subtype"],["literal",["subway","funicular"]]],"hsla(202, 80%, 48%, 0)","hsla(202, 80%, 48%, 1)"],15,["case",["in",["get","subtype"],["literal",["tram","miniature","monorail","preserved"]]],"hsla(202, 80%, 48%, 0)",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"],16,["case",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"]],"line-width":["interpolate",["exponential",1.2],["zoom"],6,["case",["any",["has","service"],["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]]],0.19,0.38],19,3.63]}},{"id":"road_rail_bridge_hatching","source":"mtk","source-layer":"road","type":"line","filter":["all",["==",["get","type"],"railway"],["==",["get","crossing"],"bridge"]],"minzoom":15,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],15,["case",["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]],"hsla(202, 60%, 48%, 0)",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"],16,["case",["has","service"],"hsla(202, 60%, 48%, 1)","hsla(202, 80%, 48%, 1)"]],"line-dasharray":[0.1,8],"line-width":["interpolate",["exponential",1.2],["zoom"],6,["case",["any",["has","service"],["in",["get","subtype"],["literal",["tram","subway","miniature","funicular","monorail","preserved"]]]],0.75,1.51],19,14.52]}},{"id":"road_aerialway","source":"mtk","source-layer":"road","type":"line","filter":["in",["get","subtype"],["literal",["gondola","cable_car","mixed_lift","chair_lift","goods"]]],"minzoom":12,"maxzoom":22,"layout":{"visibility":"visible"},"paint":{"line-color":["interpolate",["linear"],["zoom"],12,"hsla(22, 25%, 38%, 0)",13,"hsla(22, 25%, 38%, 0.7)"],"line-width":["interpolate",["exponential",1.2],["zoom"],6,0.38,19,4.61]}},{"id":"road_goods_lift","type":"line","paint":{"line-color":"hsla(22, 25%, 38%, 0.7)","line-width":4.25,"line-dasharray":[0.3,15]},"filter":["all",["==",["get","type"],"aerialway"],["==",["get","subtype"],"goods"]],"layout":{"line-join":"round","visibility":"visible"},"source":"mtk","source-layer":"road","maxzoom":22,"minzoom":13},{"id":"road_chair_lift","type":"line","paint":{"line-color":["interpolate",["linear"],["zoom"],12,"hsla(22, 25%, 38%, 0)",13,"hsla(22, 25%, 38%, 0.7)"],"line-width":4.75,"line-dasharray":[0.01,8]},"filter":["==",["get","subtype"],"chair_lift"],"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"source":"mtk","source-layer":"road","maxzoom":22,"minzoom":12},{"id":"road_gondola","type":"line","paint":{"line-color":["interpolate",["linear"],["zoom"],12,"hsla(22, 25%, 38%, 0)",13,"hsla(22, 25%, 38%, 0.7)"],"line-width":2.25,"line-dasharray":[1.5,15],"line-gap-width":2.62},"filter":["in",["get","subtype"],["literal",["gondola","cable_car","mixed_lift"]]],"layout":{"line-cap":"round","line-join":"round","visibility":"visible"},"source":"mtk","source-layer":"road","maxzoom":22,"minzoom":12},{"id":"road_access_no","source":"mtk","source-layer":"road","type":"symbol","filter":["all",["==",["get","access"],"no"],["in",["get","type"],["literal",["minor","raceway","service","track","path","via_ferrata"]]]],"minzoom":15,"maxzoom":22,"layout":{"icon-image":"sdf:no_access","icon-padding":14,"icon-rotation-alignment":"map","icon-rotate":90,"icon-size":["interpolate",["linear"],["zoom"],15,0.41,18,0.54],"symbol-placement":"line","symbol-spacing":80,"visibility":"visible"},"paint":{"icon-color":"hsla(315, 0%, 60%, 1)","icon-halo-color":"hsla(315, 0%, 100%, 1)","icon-halo-width":2}},{"id":"road_minor_oneway_arrows","source":"mtk","source-layer":"road","type":"symbol","filter":["step",["zoom"],["all",["==",["get","oneway"],1],["==",["get","type"],"minor"]],16,["all",["==",["get","oneway"],1],["in",["get","type"],["literal",["minor","raceway","service","track"]]]]],"minzoom":15,"maxzoom":22,"layout":{"icon-image":"sdf:oneway","icon-padding":14,"icon-rotation-alignment":"map","icon-size":["interpolate",["linear"],["zoom"],15,0.49,18,0.65],"symbol-placement":"line","symbol-spacing":250,"visibility":"visible"},"paint":{"icon-color":"hsla(22, 30%, 60%, 1)","icon-halo-color":"hsla(22, 30%, 100%, 1)","icon-halo-width":2}},{"id":"road_major_oneway_arrows","source":"mtk","source-layer":"road","type":"symbol","filter":["all",["==",["get","oneway"],1],["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]]],"minzoom":15,"maxzoom":22,"layout":{"icon-image":"sdf:oneway","icon-padding":14,"icon-rotation-alignment":"map","icon-size":["interpolate",["linear"],["zoom"],15,0.49,18,0.65],"symbol-placement":"line","symbol-spacing":250,"visibility":"visible"},"paint":{"icon-color":"hsla(22, 30%, 60%, 1)","icon-halo-color":"hsla(22, 30%, 100%, 1)","icon-halo-width":2}},{"id":"building_num_label","source":"mtk","source-layer":"housenum_label","type":"symbol","minzoom":17,"maxzoom":22,"layout":{"text-field":["get","housenumber"],"text-font":["literal",["Proza Libre Medium"]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],9,5,16,10.45],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 70%, 1)","text-halo-color":"hsla(315, 0%, 100%, 0.8)","text-halo-width":0.5}},{"id":"poi_label_symbol_rank_5","source":"mtk","source-layer":"poi_label","type":"symbol","filter":["all",["!",["in",["get","type"],["literal",["peak","mountain_pass","entrance","park","garden","cemetery","drag_lift","tree"]]]],[">",["get","rank_new"],22],["!",["in",["get","category"],["literal",["peak","shop"]]]]],"minzoom":15,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"top","text-justify":"center","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Semibold"]],["literal",["Noto Sans Regular"]]],"text-offset":["literal",[0,0.8]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,4.89,25,2.15],18,["interpolate",["linear"],["get","rank_new"],1,23.75,25,10.45]],"icon-image":["concat","sdf:",["get","type"]],"icon-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"icon-size":["interpolate",["linear"],["zoom"],7,["interpolate",["linear"],["get","rank_new"],1,0.42,25,0.28],18,["interpolate",["linear"],["get","rank_new"],1,1.31,25,0.87]],"visibility":"visible"},"paint":{"text-color":["match",["get","category"],"religion","hsla(315, 0%, 60%, 1)","food","hsla(315, 10%, 45%, 1)","shop","hsla(315, 0%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 0%, 40%, 1)","traffic","hsla(315, 0%, 60%, 1)","attraction","hsla(315, 0%, 50%, 1)","health","hsla(315, 10%, 60%, 1)","public","hsla(315, 0%, 60%, 1)","water","hsla(315, 10%, 50%, 1)","hsla(315, 0%, 50%, 1)"],"text-halo-color":["match",["get","category"],"religion","hsla(315, 0%, 100%, 0.8)","food","hsla(315, 10%, 100%, 0.8)","shop","hsla(315, 0%, 100%, 0.8)","education","hsla(315, 0%, 100%, 0.8)","sport","hsla(315, 0%, 100%, 0.8)","traffic","hsla(315, 0%, 100%, 0.8)","attraction","hsla(315, 0%, 100%, 0.8)","health","hsla(315, 10%, 100%, 0.8)","public","hsla(315, 0%, 100%, 0.8)","water","hsla(315, 10%, 100%, 0.8)","hsla(315, 0%, 100%, 0.8)"],"text-halo-width":0.5,"text-halo-blur":0.5,"icon-color":["match",["get","category"],"religion","hsla(315, 0%, 60%, 1)","food","hsla(315, 10%, 45%, 1)","shop","hsla(315, 0%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 0%, 40%, 1)","traffic","hsla(315, 0%, 60%, 1)","attraction","hsla(315, 0%, 50%, 1)","health","hsla(315, 10%, 60%, 1)","public","hsla(315, 0%, 60%, 1)","water","hsla(315, 10%, 50%, 1)","hsla(315, 0%, 50%, 1)"],"icon-halo-color":["match",["get","category"],"religion","hsla(315, 0%, 100%, 1)","food","hsla(315, 10%, 100%, 1)","shop","hsla(315, 0%, 100%, 1)","education","hsla(315, 0%, 100%, 1)","sport","hsla(315, 0%, 100%, 1)","traffic","hsla(315, 0%, 100%, 1)","attraction","hsla(315, 0%, 100%, 1)","health","hsla(315, 10%, 100%, 1)","public","hsla(315, 0%, 100%, 1)","water","hsla(315, 10%, 100%, 1)","hsla(315, 0%, 100%, 1)"],"icon-halo-width":1.5,"icon-halo-blur":1.5}},{"id":"road_aerialway_label","source":"mtk","source-layer":"road_label","type":"symbol","filter":["in",["get","subtype"],["literal",["gondola","cable_car","chair_lift","goods"]]],"minzoom":14,"maxzoom":22,"layout":{"symbol-placement":"line","symbol-spacing":["interpolate",["linear"],["zoom"],10,100,19,600],"text-field":["case",["has","name"],["get","name"],["get","name"]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Medium"]],["literal",["Noto Sans Regular"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,7.45,16,12.62],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 30%, 1)","text-halo-blur":0.5,"text-halo-color":"hsla(315, 0%, 100%, 0.8)","text-halo-width":1}},{"id":"road_rail_label","source":"mtk","source-layer":"road_label","type":"symbol","filter":["in",["get","subtype"],["literal",["rail","narrow_gauge","light_rail","miniature","preserved","funicular"]]],"minzoom":7,"maxzoom":22,"layout":{"symbol-placement":"line","symbol-spacing":["interpolate",["linear"],["zoom"],10,100,19,600],"text-field":["case",["has","name"],["get","name"],["get","name"]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Medium"]],["literal",["Noto Sans Regular"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,8.28,16,14.02],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 30%, 1)","text-halo-blur":0.5,"text-halo-color":"hsla(315, 0%, 100%, 0.8)","text-halo-width":1}},{"id":"road_ferry_label","source":"mtk","source-layer":"road_label","type":"symbol","filter":["==",["get","type"],"ferry"],"minzoom":8,"maxzoom":22,"layout":{"symbol-placement":"line","symbol-spacing":["interpolate",["linear"],["zoom"],10,100,19,600],"text-field":["case",["has","name"],["get","name"],["get","name"]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Bold Italic"]],["literal",["Noto Sans Regular"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],12,10.22,16,15.58],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 60%, 100%, 1)","text-halo-blur":1.5,"text-halo-color":"hsla(315, 40%, 65%, 1)","text-halo-width":1.5}},{"id":"road_minor_label","source":"mtk","source-layer":"road_label","type":"symbol","filter":["in",["get","type"],["literal",["minor","raceway","track"]]],"minzoom":14,"maxzoom":22,"layout":{"symbol-placement":"line","symbol-spacing":["interpolate",["linear"],["zoom"],10,100,19,600],"text-field":["case",["has","name"],["get","name"],["get","name"]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Medium"]],["literal",["Noto Sans Regular"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,7.45,16,12.62],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 30%, 1)","text-halo-blur":0.5,"text-halo-color":"hsla(315, 0%, 100%, 0.8)","text-halo-width":1}},{"id":"water_label_line_rank_5","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],21],["!=",["get","crossing"],"tunnel"]],"minzoom":14,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-avoid-edges":false,"symbol-placement":"line","symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["get","rank"],1,26.13,17,13.06],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_point_rank_5","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],21]],"minzoom":13,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-placement":"point","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.87,23,2.35],18,["interpolate",["linear"],["get","rank"],1,28.5,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1.5,"text-halo-blur":1.5}},{"id":"place_label_line_rank_5","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":14,"maxzoom":22,"filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],21],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-placement":"line-center","symbol-sort-key":["get","rank"],"symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["get","rank"],1,26.13,17,13.06],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]]},"paint":{"text-color":["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"],"text-halo-color":["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"],"text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_rank_5","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":13,"maxzoom":22,"filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],21],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-sort-key":["get","rank"],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["match",["get","category"],"country",["literal",["Proza Libre Regular"]],"capital",["literal",["Proza Libre Bold"]],"big_place",["literal",["Proza Libre Bold"]],"small_place",["literal",["Proza Libre Medium"]],"other",["literal",["Proza Libre Italic"]],"park",["literal",["Proza Libre Italic"]],["literal",["Proza Libre Bold Italic"]]],["match",["get","category"],"country",["literal",["Noto Sans Regular"]],"capital",["literal",["Noto Sans Bold"]],"big_place",["literal",["Noto Sans Bold"]],"small_place",["literal",["Noto Sans Regular"]],"other",["literal",["Noto Sans Italic"]],"park",["literal",["Noto Sans Italic"]],["literal",["Noto Sans Bold Italic"]]]],"text-pitch-alignment":"viewport","text-transform":["case",["in",["get","category"],["literal",["country","capital"]]],"uppercase","none"],"text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,6.36,23,2.35],18,["interpolate",["linear"],["get","rank"],1,30.88,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["match",["get","category"],["country","other"],["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0],0]],"text-offset":["literal",[0,-0.2]]},"paint":{"text-color":["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]],"text-halo-color":["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"],"text-halo-width":1,"text-halo-blur":1}},{"id":"poi_label_symbol_rank_4","source":"mtk","source-layer":"poi_label","type":"symbol","filter":["all",["!",["in",["get","type"],["literal",["peak","mountain_pass","entrance","park","garden","cemetery","drag_lift","tree"]]]],[">",["get","rank_new"],19],["<=",["get","rank_new"],22],["!",["in",["get","category"],["literal",["peak","shop"]]]]],"minzoom":13,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"top","text-justify":"center","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Semibold"]],["literal",["Noto Sans Regular"]]],"text-offset":["literal",[0,0.8]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,4.89,25,2.15],18,["interpolate",["linear"],["get","rank_new"],1,23.75,25,10.45]],"icon-image":["concat","sdf:",["get","type"]],"icon-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"icon-size":["interpolate",["linear"],["zoom"],7,["interpolate",["linear"],["get","rank_new"],1,0.42,25,0.28],18,["interpolate",["linear"],["get","rank_new"],1,1.31,25,0.87]],"visibility":"visible"},"paint":{"text-color":["match",["get","category"],"religion","hsla(315, 0%, 60%, 1)","food","hsla(315, 10%, 45%, 1)","shop","hsla(315, 0%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 0%, 50%, 1)","traffic","hsla(315, 0%, 60%, 1)","attraction","hsla(315, 10%, 50%, 1)","health","hsla(315, 10%, 60%, 1)","public","hsla(315, 0%, 60%, 1)","water","hsla(315, 10%, 50%, 1)","hsla(315, 0%, 45%, 1)"],"text-halo-color":["match",["get","category"],"religion","hsla(315, 0%, 100%, 0.8)","food","hsla(315, 10%, 100%, 0.8)","shop","hsla(315, 0%, 100%, 0.8)","education","hsla(315, 0%, 100%, 0.8)","sport","hsla(315, 0%, 100%, 0.8)","traffic","hsla(315, 0%, 100%, 0.8)","attraction","hsla(315, 10%, 100%, 0.8)","health","hsla(315, 10%, 100%, 0.8)","public","hsla(315, 0%, 100%, 0.8)","water","hsla(315, 10%, 100%, 0.8)","hsla(315, 0%, 100%, 0.8)"],"text-halo-width":0.5,"text-halo-blur":0.5,"icon-color":["match",["get","category"],"religion","hsla(315, 0%, 60%, 1)","food","hsla(315, 10%, 45%, 1)","shop","hsla(315, 0%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 0%, 50%, 1)","traffic","hsla(315, 0%, 60%, 1)","attraction","hsla(315, 10%, 50%, 1)","health","hsla(315, 10%, 60%, 1)","public","hsla(315, 0%, 60%, 1)","water","hsla(315, 10%, 50%, 1)","hsla(315, 0%, 45%, 1)"],"icon-halo-color":["match",["get","category"],"religion","hsla(315, 0%, 100%, 1)","food","hsla(315, 10%, 100%, 1)","shop","hsla(315, 0%, 100%, 1)","education","hsla(315, 0%, 100%, 1)","sport","hsla(315, 0%, 100%, 1)","traffic","hsla(315, 0%, 100%, 1)","attraction","hsla(315, 10%, 100%, 1)","health","hsla(315, 10%, 100%, 1)","public","hsla(315, 0%, 100%, 1)","water","hsla(315, 10%, 100%, 1)","hsla(315, 0%, 100%, 1)"],"icon-halo-width":1.5,"icon-halo-blur":1.5}},{"id":"road_major_label","source":"mtk","source-layer":"road_label","type":"symbol","filter":["in",["get","type"],["literal",["tertiary","secondary","primary","trunk","motorway"]]],"minzoom":8,"maxzoom":22,"layout":{"symbol-sort-key":["case",["==",["get","type"],"motorway"],1,["==",["get","type"],"trunk"],2,["==",["get","type"],"primary"],3,["==",["get","type"],"secondary"],5,6],"symbol-placement":"line","symbol-spacing":["interpolate",["linear"],["zoom"],10,100,19,600],"text-field":["case",["has","name"],["get","name"],["get","name"]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Medium"]],["literal",["Noto Sans Regular"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,8.28,16,14.02],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 30%, 1)","text-halo-blur":0.5,"text-halo-color":"hsla(315, 0%, 100%, 0.8)","text-halo-width":1}},{"id":"water_label_line_rank_4","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],17],["<=",["get","rank"],21],["!=",["get","crossing"],"tunnel"]],"minzoom":12,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-avoid-edges":false,"symbol-placement":"line","symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_point_rank_4","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],17],["<=",["get","rank"],21]],"minzoom":11,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-placement":"point","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.87,23,2.35],18,["interpolate",["linear"],["get","rank"],1,28.5,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1.5,"text-halo-blur":1.5}},{"id":"place_label_line_rank_4","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":12,"maxzoom":22,"filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],17],["<=",["get","rank"],21],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-placement":"line-center","symbol-sort-key":["get","rank"],"symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]]},"paint":{"text-color":["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"],"text-halo-color":["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"],"text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_rank_4","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":10,"maxzoom":22,"filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],17],["<=",["get","rank"],21],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-sort-key":["get","rank"],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["match",["get","category"],"country",["literal",["Proza Libre Regular"]],"capital",["literal",["Proza Libre Bold"]],"big_place",["literal",["Proza Libre Bold"]],"small_place",["literal",["Proza Libre Medium"]],"other",["literal",["Proza Libre Italic"]],"park",["literal",["Proza Libre Italic"]],["literal",["Proza Libre Bold Italic"]]],["match",["get","category"],"country",["literal",["Noto Sans Regular"]],"capital",["literal",["Noto Sans Bold"]],"big_place",["literal",["Noto Sans Bold"]],"small_place",["literal",["Noto Sans Regular"]],"other",["literal",["Noto Sans Italic"]],"park",["literal",["Noto Sans Italic"]],["literal",["Noto Sans Bold Italic"]]]],"text-pitch-alignment":"viewport","text-transform":["case",["in",["get","category"],["literal",["country","capital"]]],"uppercase","none"],"text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,6.36,23,2.35],18,["interpolate",["linear"],["get","rank"],1,30.88,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["match",["get","category"],["country","other"],["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0],0]],"text-offset":["literal",[0,-0.2]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"]],13,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"road_label_shield","source":"mtk","source-layer":"road_label","type":"symbol","filter":["all",["in",["get","type"],["literal",["motorway","trunk","primary"]]],["has","ref"]],"minzoom":7,"maxzoom":22,"paint":{"icon-color":"hsla(23, 50%, 70%, 1)","icon-halo-color":"hsla(23, 50%, 100%, 1)","icon-halo-width":1.5,"text-color":"hsla(23, 50%, 100%, 1)"},"layout":{"icon-image":"sdf:square","icon-text-fit":"both","icon-text-fit-padding":["interpolate",["linear"],["zoom"],9,["literal",[3,5,2,5]],16,["literal",[4,7,3,7]]],"icon-rotation-alignment":"viewport","symbol-placement":["step",["zoom"],"point",11,"line"],"symbol-spacing":["interpolate",["linear"],["zoom"],10,200,19,900],"text-field":["get","ref"],"text-font":["literal",["Proza Libre Bold Italic"]],"text-pitch-alignment":"viewport","text-rotation-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,8.28,16,14.02],"text-padding":["interpolate",["linear"],["zoom"],6,17,16,14],"visibility":"visible"}},{"id":"poi_label_street","source":"mtk","source-layer":"poi_label","type":"symbol","filter":["in",["get","type"],["literal",["fuel","charging_station"]]],"minzoom":13,"maxzoom":22,"paint":{"icon-color":"hsla(315, 40%, 60%, 1)","icon-halo-color":"hsla(315, 40%, 100%, 1)","icon-halo-width":1.5,"icon-halo-blur":1.5,"text-color":"hsla(315, 40%, 60%, 1)","text-halo-color":"hsla(315, 40%, 100%, 0.8)","text-halo-width":0.5,"text-halo-blur":0.5},"layout":{"text-anchor":"top","text-justify":"center","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Semibold"]],["literal",["Noto Sans Regular"]]],"text-offset":["literal",[0,0.8]],"text-optional":true,"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,4.89,25,2.15],18,["interpolate",["linear"],["get","rank_new"],1,23.75,25,10.45]],"icon-image":["concat","sdf:",["get","type"]],"icon-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"icon-size":["interpolate",["linear"],["zoom"],7,["interpolate",["linear"],["get","rank_new"],1,0.42,25,0.28],18,["interpolate",["linear"],["get","rank_new"],1,1.31,25,0.87]],"visibility":"visible"}},{"id":"road_label_street","source":"mtk","source-layer":"road_label","type":"symbol","filter":["==",["get","subtype"],"junction"],"minzoom":12,"maxzoom":22,"layout":{"symbol-placement":"point","text-field":["case",["all",["has","name"],["has","ref"]],["concat",["get","ref"]," - ",["get","name"]],["coalesce",["get","name"],["get","ref"]]],"text-font":["literal",["Proza Libre Bold Italic"]],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],11,8.28,16,14.02],"text-padding":["interpolate",["linear"],["zoom"],6,20,16,16],"visibility":"visible"},"paint":{"text-color":"hsla(22, 90%, 100%, 1)","text-halo-blur":1.5,"text-halo-color":"hsla(22, 90%, 78%, 1)","text-halo-width":1.5}},{"id":"poi_label_symbol_rank_3","source":"mtk","source-layer":"poi_label","type":"symbol","filter":["all",["!",["in",["get","type"],["literal",["peak","mountain_pass","entrance","park","garden","cemetery","drag_lift","tree"]]]],[">",["get","rank_new"],13],["<=",["get","rank_new"],19],["!",["in",["get","category"],["literal",["peak","shop"]]]]],"minzoom":10,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"top","text-justify":"center","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Semibold"]],["literal",["Noto Sans Regular"]]],"text-offset":["interpolate",["linear"],["zoom"],8,["literal",[0,0.5]],15,["literal",[0,0.8]]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,4.89,25,2.15],18,["interpolate",["linear"],["get","rank_new"],1,23.75,25,10.45]],"icon-image":["concat","sdf:",["get","type"]],"icon-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"icon-size":["interpolate",["linear"],["zoom"],7,["interpolate",["linear"],["get","rank_new"],1,0.42,25,0.28],18,["interpolate",["linear"],["get","rank_new"],1,1.31,25,0.87]],"visibility":"visible"},"paint":{"text-color":["match",["get","category"],"religion","hsla(315, 10%, 60%, 1)","food","hsla(315, 20%, 40%, 1)","shop","hsla(315, 10%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 10%, 50%, 1)","traffic","hsla(315, 10%, 60%, 1)","attraction","hsla(315, 20%, 50%, 1)","health","hsla(315, 20%, 60%, 1)","public","hsla(315, 10%, 60%, 1)","water","hsla(315, 20%, 50%, 1)","hsla(315, 0%, 40%, 1)"],"text-halo-color":["match",["get","category"],"religion","hsla(315, 10%, 100%, 0.8)","food","hsla(315, 20%, 100%, 0.8)","shop","hsla(315, 10%, 100%, 0.8)","education","hsla(315, 0%, 100%, 0.8)","sport","hsla(315, 10%, 100%, 0.8)","traffic","hsla(315, 10%, 100%, 0.8)","attraction","hsla(315, 20%, 100%, 0.8)","health","hsla(315, 20%, 100%, 0.8)","public","hsla(315, 10%, 100%, 0.8)","water","hsla(315, 20%, 100%, 0.8)","hsla(315, 0%, 100%, 0.8)"],"text-halo-width":0.5,"text-halo-blur":0.5,"icon-color":["match",["get","category"],"religion","hsla(315, 10%, 60%, 1)","food","hsla(315, 20%, 40%, 1)","shop","hsla(315, 10%, 50%, 1)","education","hsla(315, 0%, 60%, 1)","sport","hsla(315, 10%, 50%, 1)","traffic","hsla(315, 10%, 60%, 1)","attraction","hsla(315, 20%, 50%, 1)","health","hsla(315, 20%, 60%, 1)","public","hsla(315, 10%, 60%, 1)","water","hsla(315, 20%, 50%, 1)","hsla(315, 0%, 40%, 1)"],"icon-halo-color":["match",["get","category"],"religion","hsla(315, 10%, 100%, 1)","food","hsla(315, 20%, 100%, 1)","shop","hsla(315, 10%, 100%, 1)","education","hsla(315, 0%, 100%, 1)","sport","hsla(315, 10%, 100%, 1)","traffic","hsla(315, 10%, 100%, 1)","attraction","hsla(315, 20%, 100%, 1)","health","hsla(315, 20%, 100%, 1)","public","hsla(315, 10%, 100%, 1)","water","hsla(315, 20%, 100%, 1)","hsla(315, 0%, 100%, 1)"],"icon-halo-width":1.5,"icon-halo-blur":1.5}},{"id":"water_label_line_rank_3","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],13],["<=",["get","rank"],17],["!=",["get","crossing"],"tunnel"]],"minzoom":9,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-avoid-edges":false,"symbol-placement":"line","symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_point_rank_3","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],13],["<=",["get","rank"],17]],"minzoom":9,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-placement":"point","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.87,23,2.35],18,["interpolate",["linear"],["get","rank"],1,28.5,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1.5,"text-halo-blur":1.5}},{"id":"poi_label_peak_rank_3","source":"mtk","source-layer":"poi_label","type":"symbol","minzoom":10,"maxzoom":22,"filter":["all",["in",["get","type"],["literal",["peak","mountain_pass"]]],[">",["get","rank_new"],13],["<=",["get","rank_new"],17]],"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"center","text-justify":"left","text-field":["case",["!",["has","is_nonlatin"]],["concat",["get","name"],"\\n",["get","ele"]],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]],"\\n",["get","ele"]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,5.38,25,0.98],18,["interpolate",["linear"],["get","rank_new"],1,31.61,25,5.75]],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 20%, 1)","text-halo-color":"hsla(315, 0%, 90%, 0.8)","text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_line_rank_3","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":10,"maxzoom":22,"filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],13],["<=",["get","rank"],17],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-placement":"line-center","symbol-sort-key":["get","rank"],"symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"],13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_rank_3","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":6,"maxzoom":22,"filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],13],["<=",["get","rank"],17],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-sort-key":["get","rank"],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["match",["get","category"],"country",["literal",["Proza Libre Regular"]],"capital",["literal",["Proza Libre Bold"]],"big_place",["literal",["Proza Libre Bold"]],"small_place",["literal",["Proza Libre Medium"]],"other",["literal",["Proza Libre Italic"]],"park",["literal",["Proza Libre Italic"]],["literal",["Proza Libre Bold Italic"]]],["match",["get","category"],"country",["literal",["Noto Sans Regular"]],"capital",["literal",["Noto Sans Bold"]],"big_place",["literal",["Noto Sans Bold"]],"small_place",["literal",["Noto Sans Regular"]],"other",["literal",["Noto Sans Italic"]],"park",["literal",["Noto Sans Italic"]],["literal",["Noto Sans Bold Italic"]]]],"text-pitch-alignment":"viewport","text-transform":["case",["in",["get","category"],["literal",["country","capital"]]],"uppercase","none"],"text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,6.36,23,2.35],18,["interpolate",["linear"],["get","rank"],1,30.88,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["match",["get","category"],["country","other"],["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0],0]],"text-offset":["literal",[0,-0.2]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"]],13,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"poi_label_symbol_rank_2","source":"mtk","source-layer":"poi_label","type":"symbol","filter":["all",["!",["in",["get","type"],["literal",["peak","mountain_pass","entrance","park","garden","cemetery","drag_lift","tree"]]]],[">",["get","rank_new"],10],["<=",["get","rank_new"],13],["!",["in",["get","category"],["literal",["peak","shop"]]]]],"minzoom":7,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"top","text-justify":"center","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Semibold"]],["literal",["Noto Sans Regular"]]],"text-offset":["interpolate",["linear"],["zoom"],8,["literal",[0,0.5]],15,["literal",[0,0.8]]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,4.89,25,2.15],18,["interpolate",["linear"],["get","rank_new"],1,23.75,25,10.45]],"icon-image":["concat","sdf:",["get","type"]],"icon-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"icon-size":["interpolate",["linear"],["zoom"],7,["interpolate",["linear"],["get","rank_new"],1,0.42,25,0.28],18,["interpolate",["linear"],["get","rank_new"],1,1.31,25,0.87]],"visibility":"visible"},"paint":{"text-color":["match",["get","category"],"religion","hsla(315, 20%, 60%, 1)","food","hsla(315, 20%, 40%, 1)","shop","hsla(315, 10%, 50%, 1)","education","hsla(315, 10%, 60%, 1)","sport","hsla(315, 20%, 50%, 1)","traffic","hsla(315, 20%, 60%, 1)","attraction","hsla(315, 20%, 50%, 1)","health","hsla(315, 20%, 60%, 1)","public","hsla(315, 20%, 60%, 1)","water","hsla(315, 20%, 50%, 1)","hsla(315, 0%, 40%, 1)"],"text-halo-color":["match",["get","category"],"religion","hsla(315, 20%, 100%, 0.8)","food","hsla(315, 20%, 100%, 0.8)","shop","hsla(315, 10%, 100%, 0.8)","education","hsla(315, 10%, 100%, 0.8)","sport","hsla(315, 20%, 100%, 0.8)","traffic","hsla(315, 20%, 100%, 0.8)","attraction","hsla(315, 20%, 100%, 0.8)","health","hsla(315, 20%, 100%, 0.8)","public","hsla(315, 20%, 100%, 0.8)","water","hsla(315, 20%, 100%, 0.8)","hsla(315, 0%, 100%, 0.8)"],"text-halo-width":0.5,"text-halo-blur":0.5,"icon-color":["match",["get","category"],"religion","hsla(315, 20%, 60%, 1)","food","hsla(315, 20%, 40%, 1)","shop","hsla(315, 10%, 50%, 1)","education","hsla(315, 10%, 60%, 1)","sport","hsla(315, 20%, 50%, 1)","traffic","hsla(315, 20%, 60%, 1)","attraction","hsla(315, 20%, 50%, 1)","health","hsla(315, 20%, 60%, 1)","public","hsla(315, 20%, 60%, 1)","water","hsla(315, 20%, 50%, 1)","hsla(315, 0%, 40%, 1)"],"icon-halo-color":["match",["get","category"],"religion","hsla(315, 20%, 100%, 1)","food","hsla(315, 20%, 100%, 1)","shop","hsla(315, 10%, 100%, 1)","education","hsla(315, 10%, 100%, 1)","sport","hsla(315, 20%, 100%, 1)","traffic","hsla(315, 20%, 100%, 1)","attraction","hsla(315, 20%, 100%, 1)","health","hsla(315, 20%, 100%, 1)","public","hsla(315, 20%, 100%, 1)","water","hsla(315, 20%, 100%, 1)","hsla(315, 0%, 100%, 1)"],"icon-halo-width":1.5,"icon-halo-blur":1.5}},{"id":"water_label_line_rank_2","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],10],["<=",["get","rank"],13],["!=",["get","crossing"],"tunnel"]],"minzoom":7,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-avoid-edges":false,"symbol-placement":"line","symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_point_rank_2","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],10],["<=",["get","rank"],13]],"minzoom":6,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-placement":"point","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.87,23,2.35],18,["interpolate",["linear"],["get","rank"],1,28.5,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1.5,"text-halo-blur":1.5}},{"id":"poi_label_peak_rank_2","source":"mtk","source-layer":"poi_label","type":"symbol","minzoom":7,"maxzoom":22,"filter":["all",["in",["get","type"],["literal",["peak","mountain_pass"]]],[">",["get","rank_new"],10],["<=",["get","rank_new"],13]],"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"center","text-justify":"left","text-field":["case",["!",["has","is_nonlatin"]],["concat",["get","name"],"\\n",["get","ele"]],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]],"\\n",["get","ele"]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,5.38,25,0.98],18,["interpolate",["linear"],["get","rank_new"],1,31.61,25,5.75]],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 20%, 1)","text-halo-color":"hsla(315, 0%, 90%, 0.8)","text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_line_rank_2","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":7,"maxzoom":22,"filter":["all",["==",["geometry-type"],"LineString"],[">",["get","rank"],10],["<=",["get","rank"],13],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-placement":"line-center","symbol-sort-key":["get","rank"],"symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"],13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_rank_2","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":6,"maxzoom":22,"filter":["all",["==",["geometry-type"],"Point"],[">",["get","rank"],10],["<=",["get","rank"],13],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-sort-key":["get","rank"],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["match",["get","category"],"country",["literal",["Proza Libre Regular"]],"capital",["literal",["Proza Libre Bold"]],"big_place",["literal",["Proza Libre Bold"]],"small_place",["literal",["Proza Libre Medium"]],"other",["literal",["Proza Libre Italic"]],"park",["literal",["Proza Libre Italic"]],["literal",["Proza Libre Bold Italic"]]],["match",["get","category"],"country",["literal",["Noto Sans Regular"]],"capital",["literal",["Noto Sans Bold"]],"big_place",["literal",["Noto Sans Bold"]],"small_place",["literal",["Noto Sans Regular"]],"other",["literal",["Noto Sans Italic"]],"park",["literal",["Noto Sans Italic"]],["literal",["Noto Sans Bold Italic"]]]],"text-pitch-alignment":"viewport","text-transform":["case",["in",["get","category"],["literal",["country","capital"]]],"uppercase","none"],"text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,6.36,23,2.35],18,["interpolate",["linear"],["get","rank"],1,30.88,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["match",["get","category"],["country","other"],["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0],0]],"text-offset":["literal",[0,-0.2]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"]],13,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_line_rank_1","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"LineString"],["<=",["get","rank"],10],["!=",["get","crossing"],"tunnel"]],"minzoom":3,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-avoid-edges":false,"symbol-placement":"line","symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1,"text-halo-blur":1}},{"id":"water_label_point_rank_1","source":"mtk","source-layer":"water_label","type":"symbol","filter":["all",["==",["geometry-type"],"Point"],["<=",["get","rank"],10]],"minzoom":1,"maxzoom":22,"layout":{"symbol-sort-key":["get","rank"],"symbol-placement":"point","text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.87,23,2.35],18,["interpolate",["linear"],["get","rank"],1,28.5,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"visibility":"visible"},"paint":{"text-color":"hsla(212.5, 55%, 40%, 1)","text-halo-color":"hsla(212.5, 50%, 100%, 1)","text-halo-width":1.5,"text-halo-blur":1.5}},{"id":"poi_label_peak_rank_1","source":"mtk","source-layer":"poi_label","type":"symbol","minzoom":7,"maxzoom":22,"filter":["all",["in",["get","type"],["literal",["peak","mountain_pass"]]],["<=",["get","rank_new"],10]],"layout":{"symbol-sort-key":["get","rank_new"],"text-anchor":"center","text-justify":"left","text-field":["case",["!",["has","is_nonlatin"]],["concat",["get","name"],"\\n",["get","ele"]],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]],"\\n",["get","ele"]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-pitch-alignment":"viewport","text-size":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank_new"],1,5.38,25,0.98],18,["interpolate",["linear"],["get","rank_new"],1,31.61,25,5.75]],"visibility":"visible"},"paint":{"text-color":"hsla(315, 0%, 20%, 1)","text-halo-color":"hsla(315, 0%, 90%, 0.8)","text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_line_rank_1","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":3,"maxzoom":22,"filter":["all",["==",["geometry-type"],"LineString"],["<=",["get","rank"],10],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-placement":"line-center","symbol-sort-key":["get","rank"],"symbol-spacing":["interpolate",["exponential",0.9],["zoom"],1,73,18,1226],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["literal",["Proza Libre Italic"]],["literal",["Noto Sans Italic"]]],"text-pitch-alignment":"viewport","text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,5.38,17,2.69],14,["interpolate",["linear"],["get","rank"],1,26.13,17,13.06]],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["interpolate",["exponential",0.95],["get","rank"],1,0.95,25,0]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"],13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}},{"id":"place_label_rank_1","source":"mtk","source-layer":"place_label","type":"symbol","minzoom":1,"maxzoom":22,"filter":["all",["==",["geometry-type"],"Point"],["<=",["get","rank"],10],["!",["in",["get","category"],["literal",["winter_sports","protected_area","military"]]]]],"layout":{"visibility":"visible","symbol-sort-key":["get","rank"],"text-field":["case",["!",["has","is_nonlatin"]],["get","name"],["concat",["get","name"],"\\n",["coalesce",["get","name_en"],["get","name_fr"],["get","name_es"],["get","name_de"]]]],"text-font":["case",["!",["has","is_nonlatin"]],["match",["get","category"],"country",["literal",["Proza Libre Regular"]],"capital",["literal",["Proza Libre Bold"]],"big_place",["literal",["Proza Libre Bold"]],"small_place",["literal",["Proza Libre Medium"]],"other",["literal",["Proza Libre Italic"]],"park",["literal",["Proza Libre Italic"]],["literal",["Proza Libre Bold Italic"]]],["match",["get","category"],"country",["literal",["Noto Sans Regular"]],"capital",["literal",["Noto Sans Bold"]],"big_place",["literal",["Noto Sans Bold"]],"small_place",["literal",["Noto Sans Regular"]],"other",["literal",["Noto Sans Italic"]],"park",["literal",["Noto Sans Italic"]],["literal",["Noto Sans Bold Italic"]]]],"text-pitch-alignment":"viewport","text-transform":["case",["in",["get","category"],["literal",["country","capital"]]],"uppercase","none"],"text-size":["interpolate",["exponential",0.97],["zoom"],1,["interpolate",["linear"],["get","rank"],1,6.36,23,2.35],18,["interpolate",["linear"],["get","rank"],1,30.88,23,11.4]],"text-padding":["interpolate",["linear"],["zoom"],1,20,18,16],"text-letter-spacing":["interpolate",["linear"],["zoom"],1,0,18,["match",["get","category"],["country","other"],["interpolate",["exponential",0.95],["get","rank"],1,0.71,25,0],0]],"text-offset":["literal",[0,-0.2]]},"paint":{"text-color":["interpolate",["linear"],["zoom"],1,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 20%, 1)",25,"hsla(0, 0%, 40%, 1)"]],13,["match",["get","category"],["national_park","protected_area","park"],"hsla(-180, 35%, 35%, 1)","military","hsla(45, 25%, 60%, 1)","aboriginal_lands","hsla(95.5, 55%, 43%, 1)",["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 0%, 1)",25,"hsla(0, 0%, 20%, 1)"]]],"text-halo-color":["interpolate",["linear"],["zoom"],1,"hsla(0, 0%, 100%, 0.8)",13,["interpolate",["linear"],["get","rank"],1,"hsla(0, 0%, 85%, 0.8)",25,"hsla(0, 0%, 100%, 0.8)"]],"text-halo-width":1,"text-halo-blur":1}}]'
)


OLD_STREETS_LAYERDEFS = json.loads(
    '[{"id":"land","type":"background","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, land"},"layout":{},"paint":{"background-color":"hsl(40, 46%, 86%)"}},{"id":"national-park","type":"fill","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, land"},"source":"mapbox-streets","source-layer":"landuse_overlay","minzoom":5,"filter":["==",["get","class"],"national_park"],"layout":{},"paint":{"fill-color":"hsl(78, 50%, 73%)","fill-opacity":["interpolate",["linear"],["zoom"],5,0,6,0.5,10,0.5]}},{"id":"landuse","type":"fill","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, land"},"source":"mapbox-streets","source-layer":"landuse","minzoom":5,"filter":["match",["get","class"],["park","airport","glacier","pitch","sand","facility"],true,"cemetery",true,"school",true,"hospital",true,false],"layout":{},"paint":{"fill-color":["interpolate",["linear"],["zoom"],15,["match",["get","class"],"park","hsl(78, 50%, 73%)","airport","hsl(225, 49%, 88%)","cemetery","hsl(60, 49%, 79%)","glacier","hsl(205, 56%, 88%)","hospital","hsl(3, 47%, 84%)","pitch","hsl(78, 51%, 68%)","sand","hsl(43, 50%, 83%)","school","hsl(40, 47%, 78%)","hsl(40, 49%, 82%)"],16,["match",["get","class"],"park","hsl(78, 50%, 73%)","airport","hsl(225, 63%, 86%)","cemetery","hsl(60, 49%, 79%)","glacier","hsl(205, 56%, 88%)","hospital","hsl(3, 46%, 86%)","pitch","hsl(78, 51%, 68%)","sand","hsl(43, 50%, 83%)","school","hsl(40, 47%, 78%)","hsl(40, 49%, 82%)"]],"fill-opacity":["interpolate",["linear"],["zoom"],5,0,6,["match",["get","class"],"glacier",0.5,1]]}},{"id":"pitch-outline","type":"line","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, land"},"source":"mapbox-streets","source-layer":"landuse","minzoom":15,"filter":["==",["get","class"],"pitch"],"layout":{},"paint":{"line-color":"hsl(60, 29%, 81%)"}},{"id":"waterway","type":"line","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, water"},"source":"mapbox-streets","source-layer":"waterway","minzoom":8,"layout":{"line-cap":["step",["zoom"],"butt",11,"round"],"line-join":"round"},"paint":{"line-color":"hsl(205, 76%, 70%)","line-width":["interpolate",["exponential",1.3],["zoom"],9,["match",["get","class"],["canal","river"],0.1,0],20,["match",["get","class"],["canal","river"],8,3]],"line-opacity":["interpolate",["linear"],["zoom"],8,0,8.5,1]}},{"id":"water","type":"fill","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, water"},"source":"mapbox-streets","source-layer":"water","layout":{},"paint":{"fill-color":"hsl(205, 76%, 70%)"}},{"id":"land-structure-polygon","type":"fill","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, built"},"source":"mapbox-streets","source-layer":"structure","minzoom":13,"filter":["all",["==",["geometry-type"],"Polygon"],["==",["get","class"],"land"]],"layout":{},"paint":{"fill-color":"hsl(40, 46%, 86%)"}},{"id":"land-structure-line","type":"line","metadata":{"mapbox:featureComponent":"land-and-water","mapbox:group":"Land, water, & sky, built"},"source":"mapbox-streets","source-layer":"structure","minzoom":13,"filter":["all",["==",["geometry-type"],"LineString"],["==",["get","class"],"land"]],"layout":{"line-cap":"round"},"paint":{"line-width":["interpolate",["exponential",1.99],["zoom"],14,0.75,20,40],"line-color":"hsl(40, 46%, 86%)"}},{"id":"aeroway-polygon","type":"fill","metadata":{"mapbox:featureComponent":"transit","mapbox:group":"Transit, built"},"source":"mapbox-streets","source-layer":"aeroway","minzoom":11,"filter":["all",["==",["geometry-type"],"Polygon"],["match",["get","type"],["runway","taxiway","helipad"],true,false]],"layout":{},"paint":{"fill-color":["interpolate",["linear"],["zoom"],15,"hsl(225, 37%, 79%)",16,"hsl(225, 19%, 81%)"],"fill-opacity":["interpolate",["linear"],["zoom"],11,0,11.5,1]}},{"id":"aeroway-line","type":"line","metadata":{"mapbox:featureComponent":"transit","mapbox:group":"Transit, built"},"source":"mapbox-streets","source-layer":"aeroway","minzoom":9,"filter":["==",["geometry-type"],"LineString"],"layout":{},"paint":{"line-color":["interpolate",["linear"],["zoom"],15,"hsl(225, 37%, 79%)",16,"hsl(225, 19%, 81%)"],"line-width":["interpolate",["exponential",1.5],["zoom"],9,["match",["get","type"],"runway",1,0.5],18,["match",["get","type"],"runway",80,20]]}},{"id":"building-outline","type":"line","metadata":{"mapbox:featureComponent":"buildings","mapbox:group":"Buildings, built"},"source":"mapbox-streets","source-layer":"building","minzoom":15,"filter":["all",["!=",["get","type"],"building:part"],["==",["get","underground"],"false"]],"layout":{},"paint":{"line-color":"hsl(40, 42%, 77%)","line-width":["interpolate",["exponential",1.5],["zoom"],15,0.75,20,3],"line-opacity":["interpolate",["linear"],["zoom"],15,0,16,1]}},{"id":"building","type":"fill","metadata":{"mapbox:featureComponent":"buildings","mapbox:group":"Buildings, built"},"source":"mapbox-streets","source-layer":"building","minzoom":15,"filter":["all",["!=",["get","type"],"building:part"],["==",["get","underground"],"false"]],"layout":{},"paint":{"fill-color":["interpolate",["linear"],["zoom"],15,"hsl(40, 45%, 83%)",16,"hsl(40, 41%, 82%)"],"fill-opacity":["interpolate",["linear"],["zoom"],15,0,16,1],"fill-outline-color":"hsl(40, 42%, 77%)"}},{"id":"tunnel-path","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., tunnels"},"source":"mapbox-streets","source-layer":"road","minzoom":14,"filter":["all",["==",["get","structure"],"tunnel"],["==",["get","class"],"path"],["!=",["get","type"],"steps"],["==",["geometry-type"],"LineString"]],"layout":{},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],15,1,18,4],"line-color":"hsl(40, 42%, 77%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.75,1]],16,["literal",[1,0.75]],17,["literal",[1,0.5]]]}},{"id":"tunnel-steps","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., tunnels"},"source":"mapbox-streets","source-layer":"road","minzoom":14,"filter":["all",["==",["get","structure"],"tunnel"],["==",["get","type"],"steps"],["==",["geometry-type"],"LineString"]],"layout":{},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],15,1,16,1.6,18,6],"line-color":"hsl(40, 42%, 77%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.75,1]],16,["literal",[1,0.75]],17,["literal",[0.3,0.3]]]}},{"id":"tunnel-pedestrian","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., tunnels"},"source":"mapbox-streets","source-layer":"road","minzoom":13,"filter":["all",["==",["get","structure"],"tunnel"],["==",["get","class"],"pedestrian"],["==",["geometry-type"],"LineString"]],"layout":{},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],14,0.5,18,12],"line-color":"hsl(40, 42%, 77%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.5,0.4]],16,["literal",[1,0.2]]]}},{"id":"tunnel-simple","type":"line","metadata":{"mapbox:featureComponent":"road-network","mapbox:group":"Road network, tunnels"},"source":"mapbox-streets","source-layer":"road","minzoom":13,"filter":["all",["==",["get","structure"],"tunnel"],["step",["zoom"],["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street","street_limited","primary_link","track"],true,false],14,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","primary_link","secondary","secondary_link","tertiary","tertiary_link","street","street_limited","service","track"],true,false]],["==",["geometry-type"],"LineString"]],"layout":{},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],13,["match",["get","class"],["motorway","trunk","primary"],4,["secondary","tertiary"],2.5,["motorway_link","trunk_link","street","street_limited","primary_link"],1,0.5],18,["match",["get","class"],["motorway","trunk","primary"],32,["secondary","tertiary"],26,["motorway_link","trunk_link","street","street_limited","primary_link"],18,12]],"line-color":"hsl(38, 55%, 93%)"}},{"id":"road-path","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., surface"},"source":"mapbox-streets","source-layer":"road","minzoom":12,"filter":["all",["==",["get","class"],"path"],["step",["zoom"],["!",["match",["get","type"],["steps","sidewalk","crossing"],true,false]],16,["!=",["get","type"],"steps"]],["match",["get","structure"],["none","ford"],true,false],["==",["geometry-type"],"LineString"]],"layout":{"line-join":["step",["zoom"],"miter",14,"round"]},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],13,0.5,14,1,15,1,18,4],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[4,0.3]],15,["literal",[1.75,0.3]],16,["literal",[1,0.3]],17,["literal",[1,0.25]]]}},{"id":"road-steps","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., surface"},"source":"mapbox-streets","source-layer":"road","minzoom":14,"filter":["all",["==",["get","type"],"steps"],["match",["get","structure"],["none","ford"],true,false],["==",["geometry-type"],"LineString"]],"layout":{"line-join":"round"},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],15,1,16,1.6,18,6],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.75,1]],16,["literal",[1,0.75]],17,["literal",[0.3,0.3]]]}},{"id":"road-pedestrian","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., surface"},"source":"mapbox-streets","source-layer":"road","minzoom":12,"filter":["all",["==",["get","class"],"pedestrian"],["match",["get","structure"],["none","ford"],true,false],["==",["geometry-type"],"LineString"]],"layout":{"line-join":["step",["zoom"],"miter",14,"round"]},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],14,0.5,18,12],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.5,0.4]],16,["literal",[1,0.2]]]}},{"id":"road-simple","type":"line","metadata":{"mapbox:featureComponent":"road-network","mapbox:group":"Road network, surface"},"source":"mapbox-streets","source-layer":"road","minzoom":5,"filter":["all",["step",["zoom"],["match",["get","class"],["motorway","trunk"],true,false],6,["match",["get","class"],["motorway","trunk","primary"],true,false],8,["match",["get","class"],["motorway","trunk","primary","secondary"],true,false],10,["match",["get","class"],["motorway","trunk","primary","secondary","tertiary","motorway_link","trunk_link"],true,false],11,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street"],true,false],12,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street","street_limited","primary_link"],true,false],13,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street","street_limited","primary_link","track"],true,false],14,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","primary_link","secondary","secondary_link","tertiary","tertiary_link","street","street_limited","service","track"],true,false]],["match",["get","structure"],["none","ford"],true,false],["==",["geometry-type"],"LineString"]],"layout":{"line-cap":["step",["zoom"],"butt",14,"round"],"line-join":["step",["zoom"],"miter",14,"round"]},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],5,["match",["get","class"],["motorway","trunk","primary"],0.75,["secondary","tertiary"],0.1,0],13,["match",["get","class"],["motorway","trunk","primary"],4,["secondary","tertiary"],2.5,["motorway_link","trunk_link","primary_link","street","street_limited"],1,0.5],18,["match",["get","class"],["motorway","trunk","primary"],32,["secondary","tertiary"],26,["motorway_link","trunk_link","primary_link","street","street_limited"],18,10]],"line-color":["match",["get","class"],["primary_link","secondary_link","tertiary_link","street","street_limited","service","track"],"hsl(38, 55%, 97%)","hsl(38, 55%, 100%)"]}},{"id":"bridge-path","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., barriers-bridges"},"source":"mapbox-streets","source-layer":"road","minzoom":14,"filter":["all",["==",["get","structure"],"bridge"],["==",["get","class"],"path"],["==",["geometry-type"],"LineString"],["!=",["get","type"],"steps"]],"layout":{"line-join":"round"},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],15,1,18,4],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[4,0.3]],15,["literal",[1.75,0.3]],16,["literal",[1,0.3]],17,["literal",[1,0.25]]]}},{"id":"bridge-steps","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., barriers-bridges"},"source":"mapbox-streets","source-layer":"road","minzoom":14,"filter":["all",["==",["get","type"],"steps"],["==",["get","structure"],"bridge"],["==",["geometry-type"],"LineString"]],"layout":{"line-join":"round"},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],15,1,16,1.6,18,6],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.75,1]],16,["literal",[1,0.75]],17,["literal",[0.3,0.3]]]}},{"id":"bridge-pedestrian","type":"line","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., barriers-bridges"},"source":"mapbox-streets","source-layer":"road","minzoom":13,"filter":["all",["==",["get","structure"],"bridge"],["==",["get","class"],"pedestrian"],["==",["geometry-type"],"LineString"]],"layout":{"line-join":"round"},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],14,0.5,18,12],"line-color":"hsl(40, 47%, 96%)","line-dasharray":["step",["zoom"],["literal",[1,0]],15,["literal",[1.5,0.4]],16,["literal",[1,0.2]]]}},{"id":"bridge-case-simple","type":"line","metadata":{"mapbox:featureComponent":"road-network","mapbox:group":"Road network, bridges"},"source":"mapbox-streets","source-layer":"road","minzoom":13,"filter":["all",["==",["get","structure"],"bridge"],["step",["zoom"],["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street","street_limited","primary_link","track"],true,false],14,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","primary_link","secondary","secondary_link","tertiary","tertiary_link","street","street_limited","service","track"],true,false]],["==",["geometry-type"],"LineString"]],"layout":{"line-join":["step",["zoom"],"miter",14,"round"]},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],13,["match",["get","class"],["motorway","trunk","primary"],6,["secondary","tertiary"],4,["motorway_link","trunk_link","street","street_limited","primary_link"],2.5,1.25],18,["match",["get","class"],["motorway","trunk","primary"],36,["secondary","tertiary"],30,["motorway_link","trunk_link","street","street_limited","primary_link"],22,16]],"line-color":"hsl(40, 46%, 86%)"}},{"id":"bridge-simple","type":"line","metadata":{"mapbox:featureComponent":"road-network","mapbox:group":"Road network, bridges"},"source":"mapbox-streets","source-layer":"road","minzoom":13,"filter":["all",["==",["get","structure"],"bridge"],["step",["zoom"],["match",["get","class"],["motorway","trunk"],true,false],13,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","secondary","tertiary","street","street_limited","primary_link","track"],true,false],14,["match",["get","class"],["motorway","motorway_link","trunk","trunk_link","primary","primary_link","secondary","secondary_link","tertiary","tertiary_link","street","street_limited","service","track"],true,false]],["==",["geometry-type"],"LineString"]],"layout":{"line-cap":["step",["zoom"],"butt",14,"round"],"line-join":["step",["zoom"],"miter",14,"round"]},"paint":{"line-width":["interpolate",["exponential",1.5],["zoom"],13,["match",["get","class"],["motorway","trunk","primary"],4,["secondary","tertiary"],2.5,["motorway_link","trunk_link","street","street_limited","primary_link"],1,0.5],18,["match",["get","class"],["motorway","trunk","primary"],32,["secondary","tertiary"],26,["motorway_link","trunk_link","street","street_limited","primary_link"],18,12]],"line-color":["match",["get","class"],["primary_link","secondary_link","tertiary_link","street","street_limited","service","track"],"hsl(38, 55%, 97%)","hsl(38, 55%, 100%)"]}},{"id":"admin-1-boundary-bg","type":"line","metadata":{"mapbox:featureComponent":"admin-boundaries","mapbox:group":"Administrative boundaries, admin"},"source":"mapbox-streets","source-layer":"admin","minzoom":7,"filter":["all",["==",["get","admin_level"],1],["==",["get","maritime"],"false"],["match",["get","worldview"],["all","US"],true,false]],"layout":{"line-join":"bevel"},"paint":{"line-color":["interpolate",["linear"],["zoom"],8,"hsl(40, 46%, 86%)",16,"hsl(0, 0%, 87%)"],"line-width":["interpolate",["linear"],["zoom"],7,3.75,12,5.5],"line-opacity":["interpolate",["linear"],["zoom"],7,0,8,0.75],"line-dasharray":[1,0],"line-blur":["interpolate",["linear"],["zoom"],3,0,8,3]}},{"id":"admin-0-boundary-bg","type":"line","metadata":{"mapbox:featureComponent":"admin-boundaries","mapbox:group":"Administrative boundaries, admin"},"source":"mapbox-streets","source-layer":"admin","minzoom":1,"filter":["all",["==",["get","admin_level"],0],["==",["get","maritime"],"false"],["match",["get","worldview"],["all","US"],true,false]],"layout":{},"paint":{"line-width":["interpolate",["linear"],["zoom"],3,3.5,10,8],"line-color":["interpolate",["linear"],["zoom"],6,"hsl(40, 46%, 86%)",8,"hsl(0, 0%, 87%)"],"line-opacity":["interpolate",["linear"],["zoom"],3,0,4,0.5],"line-blur":["interpolate",["linear"],["zoom"],3,0,10,2]}},{"id":"admin-1-boundary","type":"line","metadata":{"mapbox:featureComponent":"admin-boundaries","mapbox:group":"Administrative boundaries, admin"},"source":"mapbox-streets","source-layer":"admin","minzoom":2,"filter":["all",["==",["get","admin_level"],1],["==",["get","maritime"],"false"],["match",["get","worldview"],["all","US"],true,false]],"layout":{"line-join":"round","line-cap":"round"},"paint":{"line-dasharray":["step",["zoom"],["literal",[2,0]],7,["literal",[2,2,6,2]]],"line-width":["interpolate",["linear"],["zoom"],7,0.75,12,1.5],"line-opacity":["interpolate",["linear"],["zoom"],2,0,3,1],"line-color":["interpolate",["linear"],["zoom"],3,"hsl(0, 0%, 77%)",7,"hsl(0, 0%, 62%)"]}},{"id":"admin-0-boundary","type":"line","metadata":{"mapbox:featureComponent":"admin-boundaries","mapbox:group":"Administrative boundaries, admin"},"source":"mapbox-streets","source-layer":"admin","minzoom":1,"filter":["all",["==",["get","admin_level"],0],["==",["get","disputed"],"false"],["==",["get","maritime"],"false"],["match",["get","worldview"],["all","US"],true,false]],"layout":{"line-join":"round","line-cap":"round"},"paint":{"line-color":"hsl(0, 0%, 51%)","line-width":["interpolate",["linear"],["zoom"],3,0.5,10,2],"line-dasharray":[10,0]}},{"id":"admin-0-boundary-disputed","type":"line","metadata":{"mapbox:featureComponent":"admin-boundaries","mapbox:group":"Administrative boundaries, admin"},"source":"mapbox-streets","source-layer":"admin","minzoom":1,"filter":["all",["==",["get","disputed"],"true"],["==",["get","admin_level"],0],["==",["get","maritime"],"false"],["match",["get","worldview"],["all","US"],true,false]],"layout":{"line-join":"round"},"paint":{"line-color":"hsl(0, 0%, 51%)","line-width":["interpolate",["linear"],["zoom"],3,0.5,10,2],"line-dasharray":["step",["zoom"],["literal",[3.25,3.25]],6,["literal",[2.5,2.5]],7,["literal",[2,2.25]],8,["literal",[1.75,2]]]}},{"id":"road-label-simple","type":"symbol","metadata":{"mapbox:featureComponent":"road-network","mapbox:group":"Road network, road-labels"},"source":"mapbox-streets","source-layer":"road","minzoom":12,"filter":["match",["get","class"],["motorway","trunk","primary","secondary","tertiary","street","street_limited"],true,false],"layout":{"text-size":["interpolate",["linear"],["zoom"],10,["match",["get","class"],["motorway","trunk","primary","secondary","tertiary"],10,9],18,["match",["get","class"],["motorway","trunk","primary","secondary","tertiary"],16,14]],"text-max-angle":30,"text-font":["DIN Pro Regular","Arial Unicode MS Regular"],"symbol-placement":"line","text-padding":1,"text-rotation-alignment":"map","text-pitch-alignment":"viewport","text-field":["coalesce",["get","name_en"],["get","name"]],"text-letter-spacing":0.01},"paint":{"text-color":"hsl(40, 47%, 41%)","text-halo-color":"hsl(38, 55%, 100%)","text-halo-width":1}},{"id":"path-pedestrian-label","type":"symbol","metadata":{"mapbox:featureComponent":"walking-cycling","mapbox:group":"Walking, cycling, etc., walking-cycling-labels"},"source":"mapbox-streets","source-layer":"road","minzoom":12,"filter":["step",["zoom"],["match",["get","class"],["pedestrian"],true,false],15,["match",["get","class"],["path","pedestrian"],true,false]],"layout":{"text-size":["interpolate",["linear"],["zoom"],10,["match",["get","class"],"pedestrian",9,6.5],18,["match",["get","class"],"pedestrian",14,13]],"text-max-angle":30,"text-font":["DIN Pro Regular","Arial Unicode MS Regular"],"symbol-placement":"line","text-padding":1,"text-rotation-alignment":"map","text-pitch-alignment":"viewport","text-field":["coalesce",["get","name_en"],["get","name"]],"text-letter-spacing":0.01},"paint":{"text-color":"hsl(40, 47%, 41%)","text-halo-color":"hsl(40, 46%, 95%)","text-halo-width":1,"text-halo-blur":1}},{"id":"waterway-label","type":"symbol","metadata":{"mapbox:featureComponent":"natural-features","mapbox:group":"Natural features, natural-labels"},"source":"mapbox-streets","source-layer":"natural_label","minzoom":13,"filter":["all",["match",["get","class"],["canal","river","stream"],["match",["get","worldview"],["all","US"],true,false],["disputed_canal","disputed_river","disputed_stream"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["==",["geometry-type"],"LineString"]],"layout":{"text-font":["DIN Pro Italic","Arial Unicode MS Regular"],"text-max-angle":30,"symbol-spacing":["interpolate",["linear",1],["zoom"],15,250,17,400],"text-size":["interpolate",["linear"],["zoom"],13,12,18,16],"symbol-placement":"line","text-pitch-alignment":"viewport","text-field":["coalesce",["get","name_en"],["get","name"]]},"paint":{"text-color":"hsl(205, 44%, 90%)"}},{"id":"natural-line-label","type":"symbol","metadata":{"mapbox:featureComponent":"natural-features","mapbox:group":"Natural features, natural-labels"},"source":"mapbox-streets","source-layer":"natural_label","minzoom":4,"filter":["all",["match",["get","class"],["glacier","landform"],["match",["get","worldview"],["all","US"],true,false],["disputed_glacier","disputed_landform"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["==",["geometry-type"],"LineString"],["<=",["get","filterrank"],2]],"layout":{"text-size":["step",["zoom"],["step",["get","sizerank"],18,5,12],17,["step",["get","sizerank"],18,13,12]],"text-max-angle":30,"text-field":["coalesce",["get","name_en"],["get","name"]],"text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"symbol-placement":"line-center","text-pitch-alignment":"viewport"},"paint":{"text-halo-width":0.5,"text-halo-color":"hsl(40, 53%, 100%)","text-halo-blur":0.5,"text-color":["step",["zoom"],["step",["get","sizerank"],"hsl(26, 30%, 45%)",5,"hsl(26, 35%, 35%)"],17,["step",["get","sizerank"],"hsl(26, 30%, 45%)",13,"hsl(26, 35%, 35%)"]]}},{"id":"natural-point-label","type":"symbol","metadata":{"mapbox:featureComponent":"natural-features","mapbox:group":"Natural features, natural-labels"},"source":"mapbox-streets","source-layer":"natural_label","minzoom":4,"filter":["all",["match",["get","class"],["dock","glacier","landform","water_feature","wetland"],["match",["get","worldview"],["all","US"],true,false],["disputed_dock","disputed_glacier","disputed_landform","disputed_water_feature","disputed_wetland"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["==",["geometry-type"],"Point"],["<=",["get","filterrank"],2]],"layout":{"text-size":["step",["zoom"],["step",["get","sizerank"],18,5,12],17,["step",["get","sizerank"],18,13,12]],"icon-image":["get","maki"],"text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"text-offset":["step",["zoom"],["step",["get","sizerank"],["literal",[0,0]],5,["literal",[0,0.75]]],17,["step",["get","sizerank"],["literal",[0,0]],13,["literal",[0,0.75]]]],"text-anchor":["step",["zoom"],["step",["get","sizerank"],"center",5,"top"],17,["step",["get","sizerank"],"center",13,"top"]],"text-field":["coalesce",["get","name_en"],["get","name"]]},"paint":{"icon-opacity":["step",["zoom"],["step",["get","sizerank"],0,5,1],17,["step",["get","sizerank"],0,13,1]],"text-halo-color":"hsl(40, 53%, 100%)","text-halo-width":0.5,"text-halo-blur":0.5,"text-color":["step",["zoom"],["step",["get","sizerank"],"hsl(26, 30%, 45%)",5,"hsl(26, 35%, 35%)"],17,["step",["get","sizerank"],"hsl(26, 30%, 45%)",13,"hsl(26, 35%, 35%)"]]}},{"id":"water-line-label","type":"symbol","metadata":{"mapbox:featureComponent":"natural-features","mapbox:group":"Natural features, natural-labels"},"source":"mapbox-streets","source-layer":"natural_label","filter":["all",["match",["get","class"],["bay","ocean","reservoir","sea","water"],["match",["get","worldview"],["all","US"],true,false],["disputed_bay","disputed_ocean","disputed_reservoir","disputed_sea","disputed_water"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["==",["geometry-type"],"LineString"]],"layout":{"text-size":["interpolate",["linear"],["zoom"],7,["step",["get","sizerank"],20,6,18,12,12],10,["step",["get","sizerank"],15,9,12],18,["step",["get","sizerank"],15,9,14]],"text-max-angle":30,"text-letter-spacing":["match",["get","class"],"ocean",0.25,["sea","bay"],0.15,0],"text-font":["DIN Pro Italic","Arial Unicode MS Regular"],"symbol-placement":"line-center","text-pitch-alignment":"viewport","text-field":["coalesce",["get","name_en"],["get","name"]]},"paint":{"text-color":["match",["get","class"],["bay","ocean","sea"],"hsl(205, 72%, 90%)","hsl(205, 44%, 90%)"]}},{"id":"water-point-label","type":"symbol","metadata":{"mapbox:featureComponent":"natural-features","mapbox:group":"Natural features, natural-labels"},"source":"mapbox-streets","source-layer":"natural_label","filter":["all",["match",["get","class"],["bay","ocean","reservoir","sea","water"],["match",["get","worldview"],["all","US"],true,false],["disputed_bay","disputed_ocean","disputed_reservoir","disputed_sea","disputed_water"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["==",["geometry-type"],"Point"]],"layout":{"text-line-height":1.3,"text-size":["interpolate",["linear"],["zoom"],7,["step",["get","sizerank"],20,6,15,12,12],10,["step",["get","sizerank"],15,9,12]],"text-font":["DIN Pro Italic","Arial Unicode MS Regular"],"text-field":["coalesce",["get","name_en"],["get","name"]],"text-letter-spacing":["match",["get","class"],"ocean",0.25,["bay","sea"],0.15,0.01],"text-max-width":["match",["get","class"],"ocean",4,"sea",5,["bay","water"],7,10]},"paint":{"text-color":["match",["get","class"],["bay","ocean","sea"],"hsl(205, 72%, 90%)","hsl(205, 44%, 90%)"]}},{"id":"poi-label","type":"symbol","metadata":{"mapbox:featureComponent":"point-of-interest-labels","mapbox:group":"Point of interest labels, poi-labels"},"source":"mapbox-streets","source-layer":"poi_label","minzoom":6,"filter":["<=",["get","filterrank"],["+",["step",["zoom"],0,16,1,17,2],2]],"layout":{"text-size":["step",["zoom"],["step",["get","sizerank"],18,5,12],17,["step",["get","sizerank"],18,13,12]],"icon-image":["case",["has","maki_beta"],["coalesce",["image",["get","maki_beta"]],["image",["get","maki"]]],["image",["get","maki"]]],"text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"text-offset":["step",["zoom"],["step",["get","sizerank"],["literal",[0,0]],5,["literal",[0,0.75]]],17,["step",["get","sizerank"],["literal",[0,0]],13,["literal",[0,0.75]]]],"text-anchor":["step",["zoom"],["step",["get","sizerank"],"center",5,"top"],17,["step",["get","sizerank"],"center",13,"top"]],"text-field":["coalesce",["get","name_en"],["get","name"]]},"paint":{"icon-opacity":["step",["zoom"],["step",["get","sizerank"],0,5,1],17,["step",["get","sizerank"],0,13,1]],"text-halo-color":["match",["get","class"],"park_like","hsl(78, 55%, 100%)","education","hsl(40, 52%, 100%)","medical","hsl(3, 51%, 100%)","hsl(40, 53%, 100%)"],"text-halo-width":0.5,"text-halo-blur":0.5,"text-color":["step",["zoom"],["step",["get","sizerank"],["match",["get","class"],"food_and_drink","hsl(20, 42%, 58%)","park_like","hsl(76, 51%, 26%)","education","hsl(40, 18%, 45%)","medical","hsl(3, 18%, 55%)","hsl(26, 30%, 45%)"],5,["match",["get","class"],"food_and_drink","hsl(20, 74%, 41%)","park_like","hsl(76, 50%, 15%)","education","hsl(40, 45%, 25%)","medical","hsl(3, 24%, 45%)","hsl(26, 35%, 35%)"]],17,["step",["get","sizerank"],["match",["get","class"],"food_and_drink","hsl(20, 42%, 58%)","park_like","hsl(76, 51%, 26%)","education","hsl(40, 18%, 45%)","medical","hsl(3, 18%, 55%)","hsl(26, 30%, 45%)"],13,["match",["get","class"],"food_and_drink","hsl(20, 74%, 41%)","park_like","hsl(76, 50%, 15%)","education","hsl(40, 45%, 25%)","medical","hsl(3, 24%, 45%)","hsl(26, 35%, 35%)"]]]}},{"id":"airport-label","type":"symbol","metadata":{"mapbox:featureComponent":"transit","mapbox:group":"Transit, transit-labels"},"source":"mapbox-streets","source-layer":"airport_label","minzoom":8,"filter":["match",["get","class"],["military","civil"],["match",["get","worldview"],["all","US"],true,false],["disputed_military","disputed_civil"],["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],"layout":{"text-line-height":1.1,"text-size":["step",["get","sizerank"],18,9,12],"icon-image":["get","maki"],"text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"text-offset":[0,0.75],"text-rotation-alignment":"viewport","text-anchor":"top","text-field":["step",["get","sizerank"],["coalesce",["get","name_en"],["get","name"]],15,["get","ref"]],"text-letter-spacing":0.01,"text-max-width":9},"paint":{"text-color":"hsl(225, 4%, 40%)","text-halo-color":"hsl(225, 68%, 100%)","text-halo-width":1}},{"id":"settlement-subdivision-label","type":"symbol","metadata":{"mapbox:featureComponent":"place-labels","mapbox:group":"Place labels, place-labels"},"source":"mapbox-streets","source-layer":"place_label","minzoom":10,"maxzoom":15,"filter":["all",["match",["get","class"],"settlement_subdivision",["match",["get","worldview"],["all","US"],true,false],"disputed_settlement_subdivision",["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["<=",["get","filterrank"],3]],"layout":{"text-field":["coalesce",["get","name_en"],["get","name"]],"text-transform":"uppercase","text-font":["DIN Pro Regular","Arial Unicode MS Regular"],"text-letter-spacing":["match",["get","type"],"suburb",0.15,0.1],"text-max-width":7,"text-padding":3,"text-size":["interpolate",["cubic-bezier",0.5,0,1,1],["zoom"],11,["match",["get","type"],"suburb",11,10.5],15,["match",["get","type"],"suburb",15,14]]},"paint":{"text-halo-color":"hsla(40, 53%, 100%, 0.75)","text-halo-width":1,"text-color":"hsl(0, 0%, 27%)","text-halo-blur":0.5}},{"id":"settlement-minor-label","type":"symbol","metadata":{"mapbox:featureComponent":"place-labels","mapbox:group":"Place labels, place-labels"},"source":"mapbox-streets","source-layer":"place_label","minzoom":3,"maxzoom":13,"filter":["all",["<=",["get","filterrank"],3],["match",["get","class"],"settlement",["match",["get","worldview"],["all","US"],true,false],"disputed_settlement",["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["step",["zoom"],[">",["get","symbolrank"],6],4,[">=",["get","symbolrank"],7],6,[">=",["get","symbolrank"],8],7,[">=",["get","symbolrank"],10],10,[">=",["get","symbolrank"],11],11,[">=",["get","symbolrank"],13],12,[">=",["get","symbolrank"],15]]],"layout":{"icon-image":"","text-font":["DIN Pro Regular","Arial Unicode MS Regular"],"text-radial-offset":["step",["zoom"],["match",["get","capital"],2,0.6,0.55],8,0],"text-anchor":["step",["zoom"],"center",8,"center"],"text-field":["coalesce",["get","name_en"],["get","name"]],"text-max-width":7,"text-line-height":1.1,"text-size":["interpolate",["cubic-bezier",0.2,0,0.9,1],["zoom"],3,["step",["get","symbolrank"],12,9,11,10,10.5,12,9.5,14,8.5,16,6.5,17,4],13,["step",["get","symbolrank"],23,9,21,10,19,11,17,12,16,13,15,15,13]]},"paint":{"text-color":"hsl(0, 0%, 0%)","text-halo-color":"hsl(40, 53%, 100%)","text-halo-width":1,"icon-opacity":["step",["zoom"],1,8,0],"text-halo-blur":1}},{"id":"settlement-major-label","type":"symbol","metadata":{"mapbox:featureComponent":"place-labels","mapbox:group":"Place labels, place-labels"},"source":"mapbox-streets","source-layer":"place_label","minzoom":3,"maxzoom":15,"filter":["all",["<=",["get","filterrank"],3],["match",["get","class"],"settlement",["match",["get","worldview"],["all","US"],true,false],"disputed_settlement",["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],["step",["zoom"],false,3,["<=",["get","symbolrank"],6],4,["<",["get","symbolrank"],7],6,["<",["get","symbolrank"],8],7,["<",["get","symbolrank"],10],10,["<",["get","symbolrank"],11],11,["<",["get","symbolrank"],13],12,["<",["get","symbolrank"],15],13,[">=",["get","symbolrank"],11],14,[">=",["get","symbolrank"],15]]],"layout":{"icon-image":"","text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"text-radial-offset":["step",["zoom"],["match",["get","capital"],2,0.6,0.55],8,0],"text-anchor":["step",["zoom"],"center",8,"center"],"text-field":["coalesce",["get","name_en"],["get","name"]],"text-max-width":7,"text-line-height":1.1,"text-size":["interpolate",["cubic-bezier",0.2,0,0.9,1],["zoom"],3,["step",["get","symbolrank"],13,6,12],6,["step",["get","symbolrank"],16,6,15,7,14],8,["step",["get","symbolrank"],18,9,17,10,15],15,["step",["get","symbolrank"],23,9,22,10,20,11,18,12,16,13,15,15,13]]},"paint":{"text-color":"hsl(0, 0%, 0%)","text-halo-color":"hsl(40, 53%, 100%)","text-halo-width":1,"icon-opacity":["step",["zoom"],1,8,0],"text-halo-blur":1}},{"id":"state-label","type":"symbol","metadata":{"mapbox:featureComponent":"place-labels","mapbox:group":"Place labels, place-labels"},"source":"mapbox-streets","source-layer":"place_label","minzoom":3,"maxzoom":9,"filter":["match",["get","class"],"state",["match",["get","worldview"],["all","US"],true,false],"disputed_state",["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],"layout":{"text-size":["interpolate",["cubic-bezier",0.85,0.7,0.65,1],["zoom"],4,["step",["get","symbolrank"],10,6,9.5,7,9],9,["step",["get","symbolrank"],21,6,16,7,13]],"text-transform":"uppercase","text-font":["DIN Pro Bold","Arial Unicode MS Bold"],"text-field":["step",["zoom"],["step",["get","symbolrank"],["coalesce",["get","name_en"],["get","name"]],5,["coalesce",["get","abbr"],["get","name_en"],["get","name"]]],5,["coalesce",["get","name_en"],["get","name"]]],"text-letter-spacing":0.15,"text-max-width":6},"paint":{"text-color":"hsl(0, 0%, 0%)","text-halo-color":"hsl(40, 53%, 100%)","text-halo-width":1}},{"id":"country-label","type":"symbol","metadata":{"mapbox:featureComponent":"place-labels","mapbox:group":"Place labels, place-labels"},"source":"mapbox-streets","source-layer":"place_label","minzoom":1,"maxzoom":10,"filter":["match",["get","class"],"country",["match",["get","worldview"],["all","US"],true,false],"disputed_country",["all",["==",["get","disputed"],"true"],["match",["get","worldview"],["all","US"],true,false]],false],"layout":{"icon-image":"","text-field":["coalesce",["get","name_en"],["get","name"]],"text-line-height":1.1,"text-max-width":6,"text-font":["DIN Pro Medium","Arial Unicode MS Regular"],"text-radial-offset":["step",["zoom"],0.6,8,0],"text-size":["interpolate",["cubic-bezier",0.2,0,0.7,1],["zoom"],1,["step",["get","symbolrank"],11,4,9,5,8],9,["step",["get","symbolrank"],22,4,19,5,17]]},"paint":{"icon-opacity":["step",["zoom"],["case",["has","text_anchor"],1,0],7,0],"text-color":"hsl(0, 0%, 0%)","text-halo-color":["interpolate",["linear"],["zoom"],2,"hsla(40, 53%, 100%, 0.75)",3,"hsl(40, 53%, 100%)"],"text-halo-width":1.25}}]'
)


def _references_source(layerdefinitions, source_name):
    if not isinstance(layerdefinitions, list):
        return False
    return any(
        isinstance(layer, dict) and layer.get("source") == source_name
        for layer in layerdefinitions
    )


def strip_geocode_provider(model, pk):
    obj = model.objects.filter(pk=pk).first()
    if obj and isinstance(obj.defaultconfig, dict):
        if obj.defaultconfig.pop("geocodeProvider", None) is not None:
            obj.save()


def restore_geocode_provider(model, pk):
    obj = model.objects.filter(pk=pk).first()
    if obj and isinstance(obj.defaultconfig, dict):
        obj.defaultconfig.setdefault("geocodeProvider", OLD_GEOCODE_PROVIDER)
        obj.save()


def rename_node(Node, node_id, name, alias):
    Node.objects.filter(nodeid=node_id).update(name=name, alias=alias)


def rename_widget_label(CardXNodeXWidget, node_id, label):
    CardXNodeXWidget.objects.filter(node_id=node_id).update(label=label)


def rename_widget_label_by_id(CardXNodeXWidget, widget_id, label):
    CardXNodeXWidget.objects.filter(pk=widget_id).update(label=label)


def rename_card(CardModel, card_id, name):
    CardModel.objects.filter(cardid=card_id).update(name=name)


def update_tile_value(TileModel, node_id, old_value, new_value):
    for tile in TileModel.objects.filter(data__has_key=node_id):
        node_data = tile.data.get(node_id)
        if not isinstance(node_data, dict):
            continue
        changed = False
        for localized in node_data.values():
            if isinstance(localized, dict) and localized.get("value") == old_value:
                localized["value"] = new_value
                changed = True
        if changed:
            tile.save()


def _maplibre_update_published_graphs(apps, graph_transformer):
    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []

    queryset = PublishedGraph.objects.exclude(serialized_graph__isnull=True).filter(
        language_id="en",
        publication__graph_id="ff623370-fa12-11e6-b98b-6c4008b05c4c",
    )
    for published_graph in queryset.iterator(chunk_size=batch_size):
        serialized_graph = published_graph.serialized_graph
        if graph_transformer(serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []

    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


def _rename_node_in_serialized_graph(serialized_graph, node_id, name, alias):
    changed = False
    for node in serialized_graph.get("nodes", []):
        if node.get("nodeid") == node_id and (
            node.get("name") != name or node.get("alias") != alias
        ):
            node["name"] = name
            node["alias"] = alias
            changed = True
    return changed


def _set_widget_visibility_in_serialized_graph(serialized_graph, widget_id, visible):
    changed = False
    for widget in serialized_graph.get("cards_x_nodes_x_widgets", []):
        if widget.get("id") == widget_id and widget.get("visible") != visible:
            widget["visible"] = visible
            changed = True
    return changed


def _rename_widget_label_in_serialized_graph(serialized_graph, node_id, label):
    changed = False
    for widget in serialized_graph.get("cards_x_nodes_x_widgets", []):
        if widget.get("node_id") == node_id and widget.get("label") != label:
            widget["label"] = label
            changed = True
    return changed


def _rename_widget_label_by_id_in_serialized_graph(serialized_graph, widget_id, label):
    changed = False
    for widget in serialized_graph.get("cards_x_nodes_x_widgets", []):
        if widget.get("id") == widget_id and widget.get("label") != label:
            widget["label"] = label
            changed = True
    return changed


def _rename_card_in_serialized_graph(serialized_graph, card_id, name):
    changed = False
    for card in serialized_graph.get("cards", []):
        if card.get("cardid") == card_id and card.get("name") != name:
            card["name"] = name
            changed = True
    return changed


def _rename_to_maplibre_and_hide_mapbox_key(serialized_graph):
    changed = _rename_node_in_serialized_graph(
        serialized_graph, SPRITES_NODE_ID, "MAPLIBRE_SPRITES", "maplibre_sprites"
    )
    changed |= _rename_node_in_serialized_graph(
        serialized_graph, GLYPHS_NODE_ID, "MAPLIBRE_GLYPHS", "maplibre_glyphs"
    )
    changed |= _rename_widget_label_in_serialized_graph(
        serialized_graph, SPRITES_NODE_ID, "MapLibre Sprites"
    )
    changed |= _rename_widget_label_in_serialized_graph(
        serialized_graph, GLYPHS_NODE_ID, "MapLibre Glyphs"
    )
    changed |= _set_widget_visibility_in_serialized_graph(
        serialized_graph, MAPBOX_API_KEY_WIDGET_ID, False
    )
    changed |= _rename_widget_label_by_id_in_serialized_graph(
        serialized_graph, MAPBOX_API_KEY_WIDGET_ID, "MapBox API Key (Deprecated)"
    )
    changed |= _rename_card_in_serialized_graph(
        serialized_graph, MAPLIBRE_CARD_ID, "MapLibre"
    )
    return changed


def _rename_to_mapbox_and_show_mapbox_key(serialized_graph):
    changed = _rename_node_in_serialized_graph(
        serialized_graph, SPRITES_NODE_ID, "MAPBOX_SPRITES", "mapbox_sprites"
    )
    changed |= _rename_node_in_serialized_graph(
        serialized_graph, GLYPHS_NODE_ID, "MAPBOX_GLYPHS", "mapbox_glyphs"
    )
    changed |= _rename_widget_label_in_serialized_graph(
        serialized_graph, SPRITES_NODE_ID, "Mapbox Sprites"
    )
    changed |= _rename_widget_label_in_serialized_graph(
        serialized_graph, GLYPHS_NODE_ID, "Mapbox Glyphs"
    )
    changed |= _set_widget_visibility_in_serialized_graph(
        serialized_graph, MAPBOX_API_KEY_WIDGET_ID, True
    )
    changed |= _rename_widget_label_by_id_in_serialized_graph(
        serialized_graph, MAPBOX_API_KEY_WIDGET_ID, "MapBox API Key (Optional)"
    )
    changed |= _rename_card_in_serialized_graph(
        serialized_graph, MAPLIBRE_CARD_ID, "Mapbox API"
    )
    return changed


def migrate_to_maplibre(apps, schema_editor):
    Node = apps.get_model("models", "Node")
    MapSource = apps.get_model("models", "MapSource")
    MapLayer = apps.get_model("models", "MapLayer")
    TileModel = apps.get_model("models", "TileModel")
    CardXNodeXWidget = apps.get_model("models", "CardXNodeXWidget")
    CardModel = apps.get_model("models", "CardModel")
    Widget = apps.get_model("models", "Widget")
    ReportTemplate = apps.get_model("models", "ReportTemplate")

    rename_node(Node, SPRITES_NODE_ID, "MAPLIBRE_SPRITES", "maplibre_sprites")
    rename_node(Node, GLYPHS_NODE_ID, "MAPLIBRE_GLYPHS", "maplibre_glyphs")
    rename_widget_label(CardXNodeXWidget, SPRITES_NODE_ID, "MapLibre Sprites")
    rename_widget_label(CardXNodeXWidget, GLYPHS_NODE_ID, "MapLibre Glyphs")
    rename_widget_label_by_id(
        CardXNodeXWidget, MAPBOX_API_KEY_WIDGET_ID, "MapBox API Key (Deprecated)"
    )
    rename_card(CardModel, MAPLIBRE_CARD_ID, "MapLibre")

    for name, source in NEW_MAP_SOURCES.items():
        MapSource.objects.get_or_create(name=name, defaults={"source": source})

    old_source = MapSource.objects.filter(name="mapbox-streets").first()
    if old_source and old_source.source == OLD_MAPBOX_STREETS_SOURCE:
        old_source.delete()

    streets_layer = MapLayer.objects.filter(name="streets").first()
    if streets_layer and _references_source(
        streets_layer.layerdefinitions, "mapbox-streets"
    ):
        streets_layer.layerdefinitions = NEW_STREETS_LAYERDEFS
        streets_layer.save()

    satellite_layer = MapLayer.objects.filter(name="satellite").first()
    if satellite_layer and _references_source(
        satellite_layer.layerdefinitions, "mapbox-satellite"
    ):
        satellite_layer.delete()

    satellite_source = MapSource.objects.filter(name="mapbox-satellite").first()
    if satellite_source and satellite_source.source == OLD_MAPBOX_SATELLITE_SOURCE:
        satellite_source.delete()

    update_tile_value(
        TileModel, SPRITES_NODE_ID, OLD_SPRITES_DEFAULT, NEW_SPRITES_DEFAULT
    )
    update_tile_value(TileModel, GLYPHS_NODE_ID, OLD_GLYPHS_DEFAULT, NEW_GLYPHS_DEFAULT)
    CardXNodeXWidget.objects.filter(pk=MAPBOX_API_KEY_WIDGET_ID).update(visible=False)

    strip_geocode_provider(Widget, MAP_WIDGET_ID)
    strip_geocode_provider(ReportTemplate, MAP_REPORT_TEMPLATE_ID)

    _maplibre_update_published_graphs(apps, _rename_to_maplibre_and_hide_mapbox_key)


def revert_to_mapbox(apps, schema_editor):
    Node = apps.get_model("models", "Node")
    MapSource = apps.get_model("models", "MapSource")
    MapLayer = apps.get_model("models", "MapLayer")
    TileModel = apps.get_model("models", "TileModel")
    CardXNodeXWidget = apps.get_model("models", "CardXNodeXWidget")
    CardModel = apps.get_model("models", "CardModel")
    Widget = apps.get_model("models", "Widget")
    ReportTemplate = apps.get_model("models", "ReportTemplate")

    rename_node(Node, SPRITES_NODE_ID, "MAPBOX_SPRITES", "mapbox_sprites")
    rename_node(Node, GLYPHS_NODE_ID, "MAPBOX_GLYPHS", "mapbox_glyphs")
    rename_widget_label(CardXNodeXWidget, SPRITES_NODE_ID, "Mapbox Sprites")
    rename_widget_label(CardXNodeXWidget, GLYPHS_NODE_ID, "Mapbox Glyphs")
    rename_widget_label_by_id(
        CardXNodeXWidget, MAPBOX_API_KEY_WIDGET_ID, "MapBox API Key (Optional)"
    )
    rename_card(CardModel, MAPLIBRE_CARD_ID, "Mapbox API")

    MapSource.objects.get_or_create(
        name="mapbox-streets", defaults={"source": OLD_MAPBOX_STREETS_SOURCE}
    )
    MapSource.objects.get_or_create(
        name="mapbox-satellite", defaults={"source": OLD_MAPBOX_SATELLITE_SOURCE}
    )
    MapSource.objects.filter(name__in=NEW_MAP_SOURCES.keys()).delete()

    MapLayer.objects.get_or_create(
        name="satellite",
        defaults={
            "layerdefinitions": OLD_SATELLITE_LAYERDEFS,
            "isoverlay": False,
            "icon": "",
            "activated": True,
            "addtomap": False,
        },
    )

    streets_layer = MapLayer.objects.filter(name="streets").first()
    if streets_layer and _references_source(streets_layer.layerdefinitions, "mtk"):
        streets_layer.layerdefinitions = OLD_STREETS_LAYERDEFS
        streets_layer.save()

    update_tile_value(
        TileModel, SPRITES_NODE_ID, NEW_SPRITES_DEFAULT, OLD_SPRITES_DEFAULT
    )
    update_tile_value(TileModel, GLYPHS_NODE_ID, NEW_GLYPHS_DEFAULT, OLD_GLYPHS_DEFAULT)

    CardXNodeXWidget.objects.filter(pk=MAPBOX_API_KEY_WIDGET_ID).update(visible=True)

    restore_geocode_provider(Widget, MAP_WIDGET_ID)
    restore_geocode_provider(ReportTemplate, MAP_REPORT_TEMPLATE_ID)

    _maplibre_update_published_graphs(apps, _rename_to_mapbox_and_show_mapbox_key)


# ----------------------------------------------------------------------
# 12913_remove_geocoders
# ----------------------------------------------------------------------

MAPBOX_GEOCODER_ID = "10000000-0000-0000-0000-010000000000"


def restore_mapbox_geocoder(apps, schema_editor):
    Geocoder = apps.get_model("models", "Geocoder")
    Geocoder.objects.get_or_create(
        geocoderid=MAPBOX_GEOCODER_ID,
        defaults={
            "name": "Mapbox",
            "component": "views/components/geocoders/mapbox",
            "api_key": "",
        },
    )


# ----------------------------------------------------------------------
# 13001_spatialview_dbroles
# ----------------------------------------------------------------------

# keep access for databases where earlier migrations created the legacy role
preserve_legacy_role = """
            alter table spatial_views disable trigger user;

            update spatial_views
            set dbroles = '["arches_spatial_views"]'::jsonb
            where exists (
                select from pg_catalog.pg_roles
                where rolname = 'arches_spatial_views'
            );

            alter table spatial_views enable trigger user;
        """


# ----------------------------------------------------------------------
# 12773_fix_relational_view_node_naming
# ----------------------------------------------------------------------


def slugify_node_aliases(apps, schema_editor):
    Node = apps.get_model("models", "Node")
    PublishedGraph = apps.get_model("models", "PublishedGraph")

    aliases_by_nodeid_by_graphid = {}
    for graph_id, nodeid, alias in Node.objects.exclude(alias="").values_list(
        "graph_id", "nodeid", "alias"
    ):
        aliases_by_nodeid_by_graphid.setdefault(graph_id, {})[nodeid] = alias

    new_aliases_by_nodeid = {}
    for graph_id, aliases_by_nodeid in aliases_by_nodeid_by_graphid.items():
        for nodeid, new_alias in get_slugified_alias_renames(aliases_by_nodeid).items():
            print(
                f"Renamed node alias '{aliases_by_nodeid[nodeid]}' to '{new_alias}' in graph {graph_id}"
            )
            new_aliases_by_nodeid[nodeid] = new_alias

    if not new_aliases_by_nodeid:
        return

    nodes_to_rename = list(Node.objects.filter(nodeid__in=new_aliases_by_nodeid))
    for node in nodes_to_rename:
        node.alias = new_aliases_by_nodeid[node.nodeid]
    Node.objects.bulk_update(nodes_to_rename, ["alias"])

    new_aliases_by_serialized_nodeid = {
        str(nodeid): new_alias for nodeid, new_alias in new_aliases_by_nodeid.items()
    }
    renamed_graph_ids = {node.graph_id for node in nodes_to_rename}
    published_graphs_to_update = {}
    for published_graph in PublishedGraph.objects.filter(
        publication__graph_id__in=renamed_graph_ids
    ):
        serialized_nodes = (published_graph.serialized_graph or {}).get("nodes", [])
        for serialized_node in serialized_nodes:
            if new_alias := new_aliases_by_serialized_nodeid.get(
                serialized_node.get("nodeid")
            ):
                serialized_node["alias"] = new_alias
                published_graphs_to_update[published_graph.pk] = published_graph
    PublishedGraph.objects.bulk_update(
        published_graphs_to_update.values(), ["serialized_graph"]
    )


# ----------------------------------------------------------------------
# 12946_arches_json_importer
# ----------------------------------------------------------------------

ARCHES_JSON_IMPORT_MODULE_PK = "0a1c9d67-8b4e-4f2a-9d31-6c5b2e7a4f18"


def add_arches_json_importer_module(apps, schema_editor):
    ETLModule = apps.get_model("models", "ETLModule")
    max_helpsortorder = ETLModule.objects.aggregate(
        max_helpsortorder=Max(F("helpsortorder"))
    )["max_helpsortorder"]

    ETLModule.objects.update_or_create(
        pk=ARCHES_JSON_IMPORT_MODULE_PK,
        defaults={
            "name": "Import Arches JSON",
            "icon": "fa fa-upload",
            "etl_type": "import",
            "component": "views/components/etl_modules/arches-json-importer",
            "componentname": "arches-json-importer",
            "modulename": "arches_json_importer.py",
            "classname": "ArchesJsonImporter",
            "config": {
                "bgColor": "#4a6670",
                "circleColor": "#6c8a95",
                "show": True,
                "celeryByteSizeLimit": 100000,
                "logTileValues": False,
            },
            "reversible": True,
            "slug": "arches-json-importer",
            "description": "Import Arches JSON business data in bulk",
            "helptemplate": "arches-json-importer-help",
            "helpsortorder": (max_helpsortorder or 0) + 1,
        },
    )


def remove_arches_json_importer_module(apps, schema_editor):
    ETLModule = apps.get_model("models", "ETLModule")
    ETLModule.objects.filter(pk=ARCHES_JSON_IMPORT_MODULE_PK).delete()


# ----------------------------------------------------------------------
# 12903_relationship_source_node_config
# ----------------------------------------------------------------------

RESOURCE_INSTANCE_DATATYPES = ("resource-instance", "resource-instance-list")


UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)


def _relationship_source_update_published_graphs(apps, graph_transformer):
    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []

    queryset = PublishedGraph.objects.exclude(serialized_graph__isnull=True)
    for published_graph in queryset.iterator(chunk_size=batch_size):
        if graph_transformer(published_graph.serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []

    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


def _resource_instance_graph_configs(serialized_graph):
    for node in serialized_graph.get("nodes") or []:
        if node.get("datatype") not in RESOURCE_INSTANCE_DATATYPES:
            continue
        graphs = (node.get("config") or {}).get("graphs")
        if isinstance(graphs, list):
            for graph_config in graphs:
                if isinstance(graph_config, dict):
                    yield graph_config


def convert_published_graph_configs(serialized_graph):
    changed = False
    for graph_config in _resource_instance_graph_configs(serialized_graph):
        if "relationshipSource" in graph_config:
            continue

        use_ontology = graph_config.get("useOntologyRelationship") is True
        ontology_property = graph_config.pop("ontologyProperty", None)
        inverse_ontology_property = graph_config.pop("inverseOntologyProperty", None)
        relationship_concept = graph_config.pop("relationshipConcept", None)
        inverse_relationship_concept = graph_config.pop(
            "inverseRelationshipConcept", None
        )
        graph_config.pop("useOntologyRelationship", None)

        if use_ontology:
            relationship_source = "ontology"
            relationship = ontology_property
            inverse_relationship = inverse_ontology_property
        else:
            relationship = relationship_concept
            inverse_relationship = inverse_relationship_concept
            value = relationship_concept or inverse_relationship_concept
            relationship_source = (
                "concept" if not value or UUID_PATTERN.match(value) else "reference"
            )

        graph_config["relationshipSource"] = relationship_source
        graph_config["relationship"] = relationship
        graph_config["inverseRelationship"] = inverse_relationship
        changed = True
    return changed


def revert_published_graph_configs(serialized_graph):
    changed = False
    for graph_config in _resource_instance_graph_configs(serialized_graph):
        if "relationshipSource" not in graph_config:
            continue

        use_ontology = graph_config.pop("relationshipSource") == "ontology"
        relationship = graph_config.pop("relationship", None)
        inverse_relationship = graph_config.pop("inverseRelationship", None)

        graph_config["useOntologyRelationship"] = use_ontology
        graph_config["ontologyProperty"] = relationship if use_ontology else None
        graph_config["inverseOntologyProperty"] = (
            inverse_relationship if use_ontology else None
        )
        graph_config["relationshipConcept"] = None if use_ontology else relationship
        graph_config["inverseRelationshipConcept"] = (
            None if use_ontology else inverse_relationship
        )
        changed = True
    return changed


# Renames the relationship keys on each entry of every resource-instance value in
# a tile. Each tile is rewritten once, however many resource-instance nodes its
# nodegroup has, rather than once per node.
def rename_tile_data_keys(old_key, new_key, old_inverse_key, new_inverse_key):
    return f"""
        WITH ri_nodes AS (
            SELECT nodegroupid, array_agg(nodeid::text) AS nodeids
            FROM nodes
            WHERE datatype IN ('resource-instance', 'resource-instance-list')
            GROUP BY nodegroupid
        )
        UPDATE tiles t SET tiledata = (
            SELECT jsonb_object_agg(
                tile_value.key,
                CASE WHEN tile_value.key = ANY(ri.nodeids)
                    AND jsonb_typeof(tile_value.value) = 'array'
                THEN (
                    SELECT COALESCE(jsonb_agg(
                        CASE WHEN jsonb_typeof(element) = 'object' THEN
                            (element - '{old_key}' - '{old_inverse_key}')
                            || CASE WHEN element ? '{old_key}'
                                THEN jsonb_build_object('{new_key}', element->'{old_key}')
                                ELSE '{{}}'::jsonb END
                            || CASE WHEN element ? '{old_inverse_key}'
                                THEN jsonb_build_object('{new_inverse_key}', element->'{old_inverse_key}')
                                ELSE '{{}}'::jsonb END
                        ELSE element END
                        ORDER BY ordinality
                    ), '[]'::jsonb)
                    FROM jsonb_array_elements(tile_value.value)
                        WITH ORDINALITY AS elements(element, ordinality)
                )
                ELSE tile_value.value END
            )
            FROM jsonb_each(t.tiledata) tile_value
        )
        FROM ri_nodes ri
        WHERE t.nodegroupid = ri.nodegroupid
        AND EXISTS (
            SELECT 1
            FROM unnest(ri.nodeids) nodeid,
                jsonb_array_elements(
                    CASE WHEN jsonb_typeof(t.tiledata->nodeid) = 'array'
                        THEN t.tiledata->nodeid ELSE '[]'::jsonb END
                ) element
            WHERE jsonb_typeof(element) = 'object'
            AND (element ? '{old_key}' OR element ? '{old_inverse_key}')
        );
    """


# Collapse the four relationship keys on each entry of a resource-instance node's
# config.graphs into a single discriminator plus one pair of values, so that a
# relationship type can also be drawn from a controlled list:
#   useOntologyRelationship  -> relationshipSource ('ontology'|'concept'|'reference')
#     (when not using the ontology, the relationship is a 'concept' if its value is a
#     UUID (RDM value id), and a 'reference' if it is anything else, i.e. a URI from a
#     controlled list)
#   ontologyProperty         -> relationship
#   inverseOntologyProperty  -> inverseRelationship
#   relationshipConcept      -> relationship
#   inverseRelationshipConcept -> inverseRelationship
update_node_configs = """
        UPDATE nodes SET config = jsonb_set(config, '{graphs}', (
            SELECT jsonb_agg(
                (element
                    - 'useOntologyRelationship'
                    - 'ontologyProperty'
                    - 'inverseOntologyProperty'
                    - 'relationshipConcept'
                    - 'inverseRelationshipConcept'
                ) || jsonb_build_object(
                    'relationshipSource',
                    CASE
                        WHEN element->>'useOntologyRelationship' = 'true' THEN 'ontology'
                        WHEN COALESCE(
                            NULLIF(element->>'relationshipConcept', ''),
                            NULLIF(element->>'inverseRelationshipConcept', '')
                        ) ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                        OR COALESCE(
                            NULLIF(element->>'relationshipConcept', ''),
                            NULLIF(element->>'inverseRelationshipConcept', '')
                        ) IS NULL THEN 'concept'
                        ELSE 'reference'
                    END,
                    'relationship',
                    CASE WHEN element->>'useOntologyRelationship' = 'true'
                        THEN element->'ontologyProperty' ELSE element->'relationshipConcept' END,
                    'inverseRelationship',
                    CASE WHEN element->>'useOntologyRelationship' = 'true'
                        THEN element->'inverseOntologyProperty' ELSE element->'inverseRelationshipConcept' END
                )
            )
            FROM jsonb_array_elements(config -> 'graphs') element
        ))
        WHERE datatype IN ('resource-instance', 'resource-instance-list')
        AND jsonb_typeof(config -> 'graphs') = 'array'
        AND jsonb_array_length(config -> 'graphs') > 0
        AND EXISTS (
            SELECT * FROM jsonb_array_elements(config -> 'graphs')
            WHERE value->'relationshipSource' IS NULL
        );
    """


# Lossy: the unused side of each pair was discarded going forward. 'concept' and
# 'reference' both restore to useOntologyRelationship false, with the relationship
# (a UUID or a URI respectively) kept in relationshipConcept.
reverse_node_configs = """
        UPDATE nodes SET config = jsonb_set(config, '{graphs}', (
            SELECT jsonb_agg(
                (element
                    - 'relationshipSource'
                    - 'relationship'
                    - 'inverseRelationship'
                ) || jsonb_build_object(
                    'useOntologyRelationship',
                    element->>'relationshipSource' = 'ontology',
                    'ontologyProperty',
                    CASE WHEN element->>'relationshipSource' = 'ontology'
                        THEN element->'relationship' ELSE 'null'::jsonb END,
                    'inverseOntologyProperty',
                    CASE WHEN element->>'relationshipSource' = 'ontology'
                        THEN element->'inverseRelationship' ELSE 'null'::jsonb END,
                    'relationshipConcept',
                    CASE WHEN element->>'relationshipSource' = 'ontology'
                        THEN 'null'::jsonb ELSE element->'relationship' END,
                    'inverseRelationshipConcept',
                    CASE WHEN element->>'relationshipSource' = 'ontology'
                        THEN 'null'::jsonb ELSE element->'inverseRelationship' END
                )
            )
            FROM jsonb_array_elements(config -> 'graphs') element
        ))
        WHERE datatype IN ('resource-instance', 'resource-instance-list')
        AND jsonb_typeof(config -> 'graphs') = 'array'
        AND jsonb_array_length(config -> 'graphs') > 0
        AND EXISTS (
            SELECT * FROM jsonb_array_elements(config -> 'graphs')
            WHERE value->'relationshipSource' IS NOT NULL
        );
    """


update_relationship_function = """
        CREATE OR REPLACE FUNCTION public.__arches_create_resource_x_resource_relationships(IN tile_id uuid)
        RETURNS boolean
        LANGUAGE 'plpgsql'
        VOLATILE
        PARALLEL UNSAFE
        COST 100

        AS $BODY$
        DECLARE
            resourceinstancefrom_id uuid;
            from_graphid uuid;
            relational_count text;
            val boolean = true;
        BEGIN
            select count(*) into relational_count from tiles where tiledata::text like '%resourceX%' and tileid = tile_id;

            IF relational_count = '0'
                THEN
                RETURN false;
            END IF;

            --https://dbfiddle.uk/?rdbms=postgres_12&fiddle=21e25754f355a492dfd7b4a134182d2e

            SELECT resourceinstanceid INTO resourceinstancefrom_id FROM tiles WHERE tileid = tile_id;
            SELECT graphid INTO from_graphid FROM resource_instances WHERE resourceinstanceid = resourceinstancefrom_id;

            DELETE FROM resource_x_resource WHERE tileid = tile_id;

            WITH updated_tiles as (
                select * from tiles t
                WHERE
                    t.tileid = tile_id
            )
            , relationships AS (
                SELECT n.nodeid, n.config,
                    jsonb_array_elements(tt.tiledata->n.nodeid::text) AS relationship
                FROM updated_tiles tt
                    LEFT JOIN nodes n ON tt.nodegroupid = n.nodegroupid
                WHERE n.datatype IN ('resource-instance-list', 'resource-instance')
                    AND tt.tiledata->>n.nodeid::text IS NOT null
            )
            , relationships2 AS (
                SELECT r.nodeid, r.config, r.relationship, (SELECT ri.graphid
                    FROM resource_instances ri
                    WHERE (r.relationship->>'resourceId')::uuid = ri.resourceinstanceid) AS to_graphid
                FROM relationships r
            )
            , relationships3 AS (
                SELECT fr.nodeid, fr.relationship, fr.to_graphid,
                (
                    SELECT graphs->>'relationship'
                    FROM jsonb_array_elements(fr.config->'graphs') AS graphs
                    WHERE graphs->>'graphid' = fr.to_graphid::text
                ) AS defaultOntologyProperty,
                (
                    SELECT graphs->>'inverseRelationship'
                    FROM jsonb_array_elements(fr.config->'graphs') AS graphs
                    WHERE graphs->>'graphid' = fr.to_graphid::text
                ) AS defaultInverseOntologyProperty
                FROM relationships2 fr
            )

            INSERT INTO resource_x_resource (
                resourcexid,
                notes,
                relationshiptype,
                inverserelationshiptype,
                resourceinstanceidfrom,
                resourceinstanceidto,
                resourceinstancefrom_graphid,
                resourceinstanceto_graphid,
                tileid,
                nodeid,
                created,
                modified
            ) (SELECT
                CASE relationship->>'resourceXresourceId'
                    WHEN '' THEN uuid_generate_v4()
                    ELSE (relationship->>'resourceXresourceId')::uuid
                END,
                '',
                CASE COALESCE(relationship->>'relationship', relationship->>'ontologyProperty')
                    WHEN '' THEN defaultOntologyProperty
                    ELSE COALESCE(relationship->>'relationship', relationship->>'ontologyProperty')
                END,
                CASE COALESCE(relationship->>'inverseRelationship', relationship->>'inverseOntologyProperty')
                    WHEN '' THEN defaultInverseOntologyProperty
                    ELSE COALESCE(relationship->>'inverseRelationship', relationship->>'inverseOntologyProperty')
                END,
                resourceinstancefrom_id,
                (relationship->>'resourceId')::uuid,
                from_graphid,
                to_graphid,
                tile_id,
                nodeid,
                now(),
                now()
            FROM relationships3);
            RETURN val;
        END;
        $BODY$;
    """


reverse_relationship_function = """
        CREATE OR REPLACE FUNCTION public.__arches_create_resource_x_resource_relationships(IN tile_id uuid)
        RETURNS boolean
        LANGUAGE 'plpgsql'
        VOLATILE
        PARALLEL UNSAFE
        COST 100

        AS $BODY$
        DECLARE
            resourceinstancefrom_id uuid;
            from_graphid uuid;
            relational_count text;
            val boolean = true;
        BEGIN
            select count(*) into relational_count from tiles where tiledata::text like '%resourceX%' and tileid = tile_id;

            IF relational_count = '0'
                THEN
                RETURN false;
            END IF;

            --https://dbfiddle.uk/?rdbms=postgres_12&fiddle=21e25754f355a492dfd7b4a134182d2e

            SELECT resourceinstanceid INTO resourceinstancefrom_id FROM tiles WHERE tileid = tile_id;
            SELECT graphid INTO from_graphid FROM resource_instances WHERE resourceinstanceid = resourceinstancefrom_id;

            DELETE FROM resource_x_resource WHERE tileid = tile_id;

            WITH updated_tiles as (
                select * from tiles t
                WHERE
                    t.tileid = tile_id
            )
            , relationships AS (
                SELECT n.nodeid, n.config,
                    jsonb_array_elements(tt.tiledata->n.nodeid::text) AS relationship
                FROM updated_tiles tt
                    LEFT JOIN nodes n ON tt.nodegroupid = n.nodegroupid
                WHERE n.datatype IN ('resource-instance-list', 'resource-instance')
                    AND tt.tiledata->>n.nodeid::text IS NOT null
            )
            , relationships2 AS (
                SELECT r.nodeid, r.config, r.relationship, (SELECT ri.graphid
                    FROM resource_instances ri
                    WHERE (r.relationship->>'resourceId')::uuid = ri.resourceinstanceid) AS to_graphid
                FROM relationships r
            )
            , relationships3 AS (
                SELECT fr.nodeid, fr.relationship, fr.to_graphid,
                (
                    SELECT graphs->>'ontologyProperty'
                    FROM jsonb_array_elements(fr.config->'graphs') AS graphs
                    WHERE graphs->>'graphid' = fr.to_graphid::text
                ) AS defaultOntologyProperty,
                (
                    SELECT graphs->>'inverseOntologyProperty'
                    FROM jsonb_array_elements(fr.config->'graphs') AS graphs
                    WHERE graphs->>'graphid' = fr.to_graphid::text
                ) AS defaultInverseOntologyProperty
                FROM relationships2 fr
            )

            INSERT INTO resource_x_resource (
                resourcexid,
                notes,
                relationshiptype,
                inverserelationshiptype,
                resourceinstanceidfrom,
                resourceinstanceidto,
                resourceinstancefrom_graphid,
                resourceinstanceto_graphid,
                tileid,
                nodeid,
                created,
                modified
            ) (SELECT
                CASE relationship->>'resourceXresourceId'
                    WHEN '' THEN uuid_generate_v4()
                    ELSE (relationship->>'resourceXresourceId')::uuid
                END,
                '',
                CASE relationship->>'ontologyProperty'
                    WHEN '' THEN defaultOntologyProperty
                    ELSE relationship->>'ontologyProperty'
                END,
                CASE relationship->>'inverseOntologyProperty'
                    WHEN '' THEN defaultInverseOntologyProperty
                    ELSE relationship->>'inverseOntologyProperty'
                END,
                resourceinstancefrom_id,
                (relationship->>'resourceId')::uuid,
                from_graphid,
                to_graphid,
                tile_id,
                nodeid,
                now(),
                now()
            FROM relationships3);
            RETURN val;
        END;
        $BODY$;
    """


update_tile_data = rename_tile_data_keys(
    "ontologyProperty",
    "relationship",
    "inverseOntologyProperty",
    "inverseRelationship",
)


reverse_tile_data = rename_tile_data_keys(
    "relationship",
    "ontologyProperty",
    "inverseRelationship",
    "inverseOntologyProperty",
)


update_refresh_function = """
        CREATE OR REPLACE FUNCTION public.__arches_refresh_tile_resource_relationships(tile_id uuid)
        RETURNS boolean
        LANGUAGE plpgsql
        AS $function$
        DECLARE
            resource_id uuid;
        BEGIN
            SELECT resourceinstanceid INTO resource_id FROM tiles WHERE tileid = tile_id;

            DELETE FROM resource_x_resource WHERE tileid = tile_id;

            WITH relationships AS (
                SELECT n.nodeid,
                    jsonb_array_elements(t.tiledata->n.nodeid::text) AS relationship
                FROM tiles t
                    LEFT JOIN nodes n ON t.nodegroupid = n.nodegroupid
                WHERE n.datatype IN ('resource-instance-list', 'resource-instance')
                    AND t.tileid = tile_id
                    AND t.tiledata->>n.nodeid::text IS NOT null
            )
            INSERT INTO resource_x_resource (
                resourcexid,
                notes,
                relationshiptype,
                resourceinstanceidfrom,
                resourceinstanceidto,
                inverserelationshiptype,
                tileid,
                nodeid,
                created,
                modified,
                resourceinstancefrom_graphid,
                resourceinstanceto_graphid
            ) SELECT
                CASE relationship->>'resourceXresourceId'
                    WHEN '' THEN uuid_generate_v4()
                    ELSE (relationship->>'resourceXresourceId')::uuid
                END,
                '',
                COALESCE(relationship->>'relationship', relationship->>'ontologyProperty'),
                resource_id,
                (relationship->>'resourceId')::uuid,
                COALESCE(relationship->>'inverseRelationship', relationship->>'inverseOntologyProperty'),
                tile_id,
                nodeid,
                now(),
                now(),
                resourcefrom.graphid,
                resourceto.graphid
            FROM relationships r
                LEFT JOIN resource_instances resourcefrom ON resourcefrom.resourceinstanceid = resource_id
                LEFT JOIN resource_instances resourceto ON resourceto.resourceinstanceid = (r.relationship ->> 'resourceId')::uuid;
            RETURN true;
        END;
        $function$
    """


reverse_refresh_function = """
        CREATE OR REPLACE FUNCTION public.__arches_refresh_tile_resource_relationships(tile_id uuid)
        RETURNS boolean
        LANGUAGE plpgsql
        AS $function$
        DECLARE
            resource_id uuid;
        BEGIN
            SELECT resourceinstanceid INTO resource_id FROM tiles WHERE tileid = tile_id;

            DELETE FROM resource_x_resource WHERE tileid = tile_id;

            WITH relationships AS (
                SELECT n.nodeid,
                    jsonb_array_elements(t.tiledata->n.nodeid::text) AS relationship
                FROM tiles t
                    LEFT JOIN nodes n ON t.nodegroupid = n.nodegroupid
                WHERE n.datatype IN ('resource-instance-list', 'resource-instance')
                    AND t.tileid = tile_id
                    AND t.tiledata->>n.nodeid::text IS NOT null
            )
            INSERT INTO resource_x_resource (
                resourcexid,
                notes,
                relationshiptype,
                resourceinstanceidfrom,
                resourceinstanceidto,
                inverserelationshiptype,
                tileid,
                nodeid,
                created,
                modified,
                resourceinstancefrom_graphid,
                resourceinstanceto_graphid
            ) SELECT
                CASE relationship->>'resourceXresourceId'
                    WHEN '' THEN uuid_generate_v4()
                    ELSE (relationship->>'resourceXresourceId')::uuid
                END,
                '',
                relationship->>'ontologyProperty',
                resource_id,
                (relationship->>'resourceId')::uuid,
                relationship->>'inverseOntologyProperty',
                tile_id,
                nodeid,
                now(),
                now(),
                resourcefrom.graphid,
                resourceto.graphid
            FROM relationships r
                LEFT JOIN resource_instances resourcefrom ON resourcefrom.resourceinstanceid = resource_id
                LEFT JOIN resource_instances resourceto ON resourceto.resourceinstanceid = (r.relationship ->> 'resourceId')::uuid;
            RETURN true;
        END;
        $function$
    """


def update_published_graphs(apps, schema_editor):
    _relationship_source_update_published_graphs(apps, convert_published_graph_configs)


def reverse_published_graphs(apps, schema_editor):
    _relationship_source_update_published_graphs(apps, revert_published_graph_configs)


# ----------------------------------------------------------------------
# 12751_widget_uneditable_config
# ----------------------------------------------------------------------


def add_uneditable_to_widgets(apps, schema_editor):
    CardXNodeXWidget = apps.get_model("models", "CardXNodeXWidget")
    Widget = apps.get_model("models", "Widget")

    for widget in Widget.objects.all():
        config = dict(widget.defaultconfig or {})
        if "uneditable" not in config:
            config["uneditable"] = False
            widget.defaultconfig = config
            widget.save()

    for card_widget in CardXNodeXWidget.objects.all():
        config = dict(card_widget.config or {})
        if "uneditable" not in config:
            config["uneditable"] = False
            card_widget.config = config
            card_widget.save()


# ----------------------------------------------------------------------
# 13155_role_permissions
# ----------------------------------------------------------------------

logger = logging.getLogger(__name__)


# Each role permission is granted to the default group that used to be checked
# by name, so upgraded instances keep the same access.
ROLE_PERMISSIONS = {
    ("resourceinstance", "edit_resources"): (
        "Can use the resource editor",
        "Resource Editor",
    ),
    ("resourceinstance", "export_resources"): (
        "Can export search results",
        "Resource Exporter",
    ),
    ("spatialview", "manage_application"): (
        "Can administer map layers, spatial views and user preferences",
        "Application Administrator",
    ),
    ("graphmodel", "manage_graphs"): (
        "Can use the Arches Designer",
        "Graph Editor",
    ),
    ("concept", "manage_rdm"): (
        "Can manage the Reference Data Manager and controlled lists",
        "RDM Administrator",
    ),
    ("resourceinstance", "edit_system_settings"): (
        "Can edit system settings",
        "System Administrator",
    ),
    ("resourceinstance", "review_resources"): (
        "Can review provisional edits",
        "Resource Reviewer",
    ),
}


def grant_role_permissions(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")

    for (model, codename), (name, group_name) in ROLE_PERMISSIONS.items():
        # post_migrate creates permissions only after every migration has run.
        content_type, _ = ContentType.objects.get_or_create(
            app_label="models", model=model
        )
        permission, _ = Permission.objects.get_or_create(
            codename=codename,
            content_type=content_type,
            defaults={"name": name},
        )
        group = Group.objects.filter(name=group_name).first()
        if group is None:
            logger.warning(
                "Group %r not found, %s was not granted", group_name, codename
            )
            continue
        permission.group_set.add(group)


def remove_role_permissions(apps, schema_editor):
    Permission = apps.get_model("auth", "Permission")
    for model, codename in ROLE_PERMISSIONS:
        Permission.objects.filter(
            codename=codename,
            content_type__app_label="models",
            content_type__model=model,
        ).delete()


# ----------------------------------------------------------------------
# 12587_remove_empty_node_default_values
# ----------------------------------------------------------------------

# Blank widget defaults that 12587_move_default_value_to_node_config copied to nodes.
# On a node they mean no default, and some fail datatype validation (a blank date),
# which makes Graph.save() raise.
EMPTY_DEFAULT_VALUES = ("", [], {})


def _remove_empty_default_values(serialized_graph):
    changed = False
    for node in serialized_graph.get("nodes", []):
        config = node.get("config") or {}
        if "defaultValue" in config and config["defaultValue"] in EMPTY_DEFAULT_VALUES:
            del config["defaultValue"]
            changed = True
    return changed


def remove_empty_node_default_values(apps, schema_editor):
    schema_editor.execute("""
        UPDATE nodes
        SET config = config - 'defaultValue'
        WHERE config->'defaultValue' IN ('""'::jsonb, '[]'::jsonb, '{}'::jsonb);
    """)

    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []
    published_graphs = PublishedGraph.objects.exclude(serialized_graph__isnull=True)
    for published_graph in published_graphs.iterator(chunk_size=batch_size):
        if _remove_empty_default_values(published_graph.serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []
    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


class Migration(migrations.Migration):

    replaces = [
        ("models", "12548_remove_whitespace_from_db_function"),
        ("models", "12587_move_default_value_to_node_config"),
        ("models", "12778_add_loadstaging_index"),
        ("models", "12779_add_multicard_resource_descriptor"),
        ("models", "12913_migrate_to_maplibre"),
        ("models", "12913_remove_geocoders"),
        ("models", "13001_spatialview_dbroles"),
        ("models", "12773_fix_relational_view_node_naming"),
        ("models", "12946_refresh_transaction_resource_relationships"),
        ("models", "12946_arches_json_importer"),
        ("models", "12903_relationship_source_node_config"),
        ("models", "12751_widget_uneditable_config"),
        ("models", "13002_tile_and_resource_row_metadata"),
        ("models", "13064_reference_datatype_relational_views"),
        ("models", "13155_role_permissions"),
        ("models", "12587_remove_empty_node_default_values"),
    ]

    dependencies = [
        ("models", "12586_tile_cardinality_check"),
    ]

    operations = [
        # 12548_remove_whitespace_from_db_function
        django_migrate_sql.operations.AlterSQL(
            name="__arches_get_nodevalue_label",
            sql="\nDROP FUNCTION IF EXISTS public.__arches_get_nodevalue_label(jsonb, uuid, text);\n\nCREATE OR REPLACE FUNCTION public.__arches_get_nodevalue_label(\n    node_value uuid,\n    in_nodeid uuid,\n    language_id text DEFAULT 'en')\n    RETURNS text\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE PARALLEL UNSAFE\nAS $BODY$\n    declare\n        return_label         text := '';\n        nodevalue_tileid     text;\n        value_nodeid         uuid;\n    begin\n\n        if node_value is null or in_nodeid is null then\n            return '';\n        end if;\n\n        select n.config ->> 'nodeid'\n        into value_nodeid\n        from nodes n\n        where n.nodeid = in_nodeid;\n\n        select __arches_get_node_display_value(t.tiledata, value_nodeid, language_id)\n        into return_label\n        from tiles t\n        where t.tileid = node_value;\n\n        if return_label is null then\n            return_label := '';\n        end if;\n\n    return return_label;\n    end;                \n$BODY$;\n",
            reverse_sql="\nDROP FUNCTION IF EXISTS public.__arches_get_nodevalue_label(jsonb, uuid, text);\n\nCREATE OR REPLACE FUNCTION public.__arches_get_nodevalue_label(\n    node_value uuid,\n    in_nodeid uuid,\n    language_id text DEFAULT 'en')\n    RETURNS text\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE PARALLEL UNSAFE\nAS $BODY$\n    declare\n        return_label         text := '';\n        nodevalue_tileid     text;\n        value_nodeid         uuid;\n    begin\n\n        if node_value is null or in_nodeid is null then\n            return '';\n        end if;\n\n        select n.config ->> 'nodeid'\n        into value_nodeid\n        from nodes n\n        where n.nodeid = in_nodeid;\n\n        select __arches_get_node_display_value(t.tiledata, value_nodeid, language_id)\n        into return_label\n        from tiles t\n        where t.tileid = node_value;\n        \n        if return_label is null then\n            return_label := '';\n        end if;\n        \n    return return_label;\n    end;                \n$BODY$;\n",
            state_reverse_sql="drop function __arches_get_nodevalue_label;",
        ),
        # 12587_move_default_value_to_node_config
        migrations.RunPython(
            move_default_value_to_node_config, move_default_value_to_widget_config
        ),
        # 12778_add_loadstaging_index
        migrations.AddIndex(
            model_name="loadstaging",
            index=models.Index(
                fields=["resourceid", "nodegroup"],
                name="load_stagin_resourc_72c547_idx",
            ),
        ),
        # 12779_add_multicard_resource_descriptor
        migrations.RunPython(
            add_multicard_resource_descriptor,
            remove_multicard_resource_descriptor,
        ),
        # 12913_migrate_to_maplibre
        migrations.RunPython(migrate_to_maplibre, revert_to_mapbox),
        # 12913_remove_geocoders
        # The map uses MaplibreGeocoder directly; the geocoders registry is unused.
        migrations.RunPython(migrations.RunPython.noop, restore_mapbox_geocoder),
        migrations.DeleteModel(name="Geocoder"),
        # 13001_spatialview_dbroles
        migrations.AddField(
            model_name="spatialview",
            name="dbroles",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
        migrations.operations.special.SeparateDatabaseAndState(
            state_operations=[
                django_migrate_sql.operations.CreateSQL(
                    name="__arches_create_spatial_view",
                    sql="\nCREATE OR REPLACE FUNCTION public.__arches_create_spatial_view(\n    spatial_view_name_slug text,\n    geometry_node_id uuid,\n    attribute_node_list jsonb,\n    schema_name text DEFAULT 'public'::text,\n    spv_description text DEFAULT 'arches spatial view'::text,\n    is_mixed_geometry_type boolean DEFAULT false,\n    language_id text DEFAULT 'en')\n    RETURNS boolean\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE STRICT PARALLEL UNSAFE\nAS $BODY$\n                declare\n                    sv_name_slug_with_geom    text;\n                    success                   boolean := false;\n                    sv_create                 text := '';\n                    att_table_name            text;\n                    g                         record;\n                    n\t\t\t\t\t\t  record;\n                    geom_list\t\t\t\t  text := '';\n                    geom_type_filter          text;\n                begin\n                    att_table_name := __arches_create_spatial_view_attribute_table(spatial_view_name_slug, geometry_node_id, attribute_node_list, schema_name, language_id);\n                    if att_table_name = 'error' then\n                        return success;\n                    end if;\n\n                    if is_mixed_geometry_type = false then\n                        geom_list := 'ST_Point,ST_LineString,ST_Polygon';\n                    else\n                        geom_list := 'mixed_geom';\n                    end if;\n\n                    for g in \n                        select unnest(string_to_array(geom_list,',')) as geometry_type\n                    loop\n                        if g.geometry_type = 'mixed_geom' then\n                            geom_type_filter := '';\n                        else\n                            geom_type_filter := format('and ST_GeometryType(geo.geom) = ''%s''',g.geometry_type);\n                        end if;\n\n                        sv_name_slug_with_geom := format('%s.%s_%s',schema_name, spatial_view_name_slug, lower(replace(g.geometry_type,'ST_','')));\n\n                        sv_create := sv_create || \n                            format('\n                            create or replace view %s AS\n                            select \n                                geo.id AS gid,\n                                geo.tileid::text AS tileid, \n                                geo.nodeid::text AS nodeid,\n                                geo.geom,\n                                att.*\n                                FROM public.geojson_geometries geo\n                                    join %s att ON geo.resourceinstanceid::text = att.resourceinstanceid::text\n                            where geo.nodeid = ''%s''\n                                %s;\n\n                            comment on view %s is ''%s'';\n\n                            ',\n                            sv_name_slug_with_geom,\n                            att_table_name,\n                            geometry_node_id::text,\n                            geom_type_filter,\n                            sv_name_slug_with_geom,\n                            spv_description);\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'gid',\n                                            'Unique geometry id. This is not guarenteed to be consistent across sessions.'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'resourceinstanceid',\n                                            'Globally unique Arches resource ID'\n                                            );\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'nodeid',\n                                            'Id for the Arches graph node containing the geometry'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'tileid',\n                                            'Id of the tile record storing the geometry'\n                                            );\n\n                            for n in\n                                with attribute_nodes as (\n                                    select * from jsonb_to_recordset(attribute_node_list) as x(nodeid uuid, description text)\n                                )\n                                select \n                                    __arches_slugify(n1.alias) as alias, \n                                    n1.nodeid, \n                                    n1.nodegroupid,\n                                    att_nodes.description\n                                from nodes n1\n                                    join (select * from attribute_nodes) att_nodes ON n1.nodeid = att_nodes.nodeid\n                            loop\n                                sv_create := sv_create || \n                                    format('\n                                        comment on column %s.%s is ''%s'';\n                                    ',\n                                    sv_name_slug_with_geom,\n                                    n.alias,\n                                    n.description);\n                            end loop;\n\n                    end loop;\n\n                    execute sv_create;\n\n                    success := true;\n\n                    return success;\n                end;\n\n$BODY$;\n",
                    reverse_sql="drop function __arches_create_spatial_view;",
                ),
            ],
        ),
        django_migrate_sql.operations.AlterSQL(
            name="__arches_create_spatial_view",
            sql="\nCREATE OR REPLACE FUNCTION public.__arches_create_spatial_view(\n    spatial_view_name_slug text,\n    geometry_node_id uuid,\n    attribute_node_list jsonb,\n    schema_name text DEFAULT 'public'::text,\n    spv_description text DEFAULT 'arches spatial view'::text,\n    is_mixed_geometry_type boolean DEFAULT false,\n    language_id text DEFAULT 'en')\n    RETURNS boolean\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE STRICT PARALLEL UNSAFE\nAS $BODY$\n                declare\n                    sv_name_slug_with_geom    text;\n                    success                   boolean := false;\n                    sv_create                 text := '';\n                    att_table_name            text;\n                    g                         record;\n                    n\t\t\t\t\t\t  record;\n                    geom_list\t\t\t\t  text := '';\n                    geom_type_filter          text;\n                    sv_names                  text[] := '{}';\n                    r                         record;\n                begin\n                    att_table_name := __arches_create_spatial_view_attribute_table(spatial_view_name_slug, geometry_node_id, attribute_node_list, schema_name, language_id);\n                    if att_table_name = 'error' then\n                        return success;\n                    end if;\n\n                    if is_mixed_geometry_type = false then\n                        geom_list := 'ST_Point,ST_LineString,ST_Polygon';\n                    else\n                        geom_list := 'mixed_geom';\n                    end if;\n\n                    for g in \n                        select unnest(string_to_array(geom_list,',')) as geometry_type\n                    loop\n                        if g.geometry_type = 'mixed_geom' then\n                            geom_type_filter := '';\n                        else\n                            geom_type_filter := format('and ST_GeometryType(geo.geom) = ''%s''',g.geometry_type);\n                        end if;\n\n                        sv_name_slug_with_geom := format('%s.%s_%s',schema_name, spatial_view_name_slug, lower(replace(g.geometry_type,'ST_','')));\n                        sv_names := sv_names || sv_name_slug_with_geom;\n\n                        sv_create := sv_create || \n                            format('\n                            create or replace view %s AS\n                            select \n                                geo.id AS gid,\n                                geo.tileid::text AS tileid, \n                                geo.nodeid::text AS nodeid,\n                                geo.geom,\n                                att.*\n                                FROM public.geojson_geometries geo\n                                    join %s att ON geo.resourceinstanceid::text = att.resourceinstanceid::text\n                            where geo.nodeid = ''%s''\n                                %s;\n\n                            comment on view %s is ''%s'';\n\n                            ',\n                            sv_name_slug_with_geom,\n                            att_table_name,\n                            geometry_node_id::text,\n                            geom_type_filter,\n                            sv_name_slug_with_geom,\n                            spv_description);\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'gid',\n                                            'Unique geometry id. This is not guarenteed to be consistent across sessions.'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'resourceinstanceid',\n                                            'Globally unique Arches resource ID'\n                                            );\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'nodeid',\n                                            'Id for the Arches graph node containing the geometry'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'tileid',\n                                            'Id of the tile record storing the geometry'\n                                            );\n\n                            for n in\n                                with attribute_nodes as (\n                                    select * from jsonb_to_recordset(attribute_node_list) as x(nodeid uuid, description text)\n                                )\n                                select \n                                    __arches_slugify(n1.alias) as alias, \n                                    n1.nodeid, \n                                    n1.nodegroupid,\n                                    att_nodes.description\n                                from nodes n1\n                                    join (select * from attribute_nodes) att_nodes ON n1.nodeid = att_nodes.nodeid\n                            loop\n                                sv_create := sv_create || \n                                    format('\n                                        comment on column %s.%s is ''%s'';\n                                    ',\n                                    sv_name_slug_with_geom,\n                                    n.alias,\n                                    n.description);\n                            end loop;\n\n                    end loop;\n\n                    execute sv_create;\n\n                    -- grant read access to the view's existing database roles\n                    for r in\n                        select pr.rolname, v.view_name\n                        from spatial_views sv\n                            cross join jsonb_array_elements_text(\n                                case when jsonb_typeof(sv.dbroles) = 'array' then sv.dbroles else '[]'::jsonb end\n                            ) as dr(rolname)\n                            join pg_roles pr on pr.rolname = dr.rolname\n                            cross join unnest(sv_names) as v(view_name)\n                        where sv.slug = spatial_view_name_slug\n                            and sv.schema = schema_name\n                    loop\n                        execute format('grant select on %s to %I;', r.view_name, r.rolname);\n                    end loop;\n\n                    success := true;\n\n                    return success;\n                end;\n\n$BODY$;\n",
            reverse_sql="\nCREATE OR REPLACE FUNCTION public.__arches_create_spatial_view(\n    spatial_view_name_slug text,\n    geometry_node_id uuid,\n    attribute_node_list jsonb,\n    schema_name text DEFAULT 'public'::text,\n    spv_description text DEFAULT 'arches spatial view'::text,\n    is_mixed_geometry_type boolean DEFAULT false,\n    language_id text DEFAULT 'en')\n    RETURNS boolean\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE STRICT PARALLEL UNSAFE\nAS $BODY$\n                declare\n                    sv_name_slug_with_geom    text;\n                    success                   boolean := false;\n                    sv_create                 text := '';\n                    att_table_name            text;\n                    g                         record;\n                    n\t\t\t\t\t\t  record;\n                    geom_list\t\t\t\t  text := '';\n                    geom_type_filter          text;\n                begin\n                    att_table_name := __arches_create_spatial_view_attribute_table(spatial_view_name_slug, geometry_node_id, attribute_node_list, schema_name, language_id);\n                    if att_table_name = 'error' then\n                        return success;\n                    end if;\n\n                    if is_mixed_geometry_type = false then\n                        geom_list := 'ST_Point,ST_LineString,ST_Polygon';\n                    else\n                        geom_list := 'mixed_geom';\n                    end if;\n\n                    for g in \n                        select unnest(string_to_array(geom_list,',')) as geometry_type\n                    loop\n                        if g.geometry_type = 'mixed_geom' then\n                            geom_type_filter := '';\n                        else\n                            geom_type_filter := format('and ST_GeometryType(geo.geom) = ''%s''',g.geometry_type);\n                        end if;\n\n                        sv_name_slug_with_geom := format('%s.%s_%s',schema_name, spatial_view_name_slug, lower(replace(g.geometry_type,'ST_','')));\n\n                        sv_create := sv_create || \n                            format('\n                            create or replace view %s AS\n                            select \n                                geo.id AS gid,\n                                geo.tileid::text AS tileid, \n                                geo.nodeid::text AS nodeid,\n                                geo.geom,\n                                att.*\n                                FROM public.geojson_geometries geo\n                                    join %s att ON geo.resourceinstanceid::text = att.resourceinstanceid::text\n                            where geo.nodeid = ''%s''\n                                %s;\n\n                            comment on view %s is ''%s'';\n\n                            ',\n                            sv_name_slug_with_geom,\n                            att_table_name,\n                            geometry_node_id::text,\n                            geom_type_filter,\n                            sv_name_slug_with_geom,\n                            spv_description);\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'gid',\n                                            'Unique geometry id. This is not guarenteed to be consistent across sessions.'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'resourceinstanceid',\n                                            'Globally unique Arches resource ID'\n                                            );\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'nodeid',\n                                            'Id for the Arches graph node containing the geometry'\n                                            );\n\n                            sv_create = sv_create || format(\n                                            'comment on column %s.%s is ''%s'';',\n                                            sv_name_slug_with_geom,\n                                            'tileid',\n                                            'Id of the tile record storing the geometry'\n                                            );\n\n                            for n in\n                                with attribute_nodes as (\n                                    select * from jsonb_to_recordset(attribute_node_list) as x(nodeid uuid, description text)\n                                )\n                                select \n                                    __arches_slugify(n1.alias) as alias, \n                                    n1.nodeid, \n                                    n1.nodegroupid,\n                                    att_nodes.description\n                                from nodes n1\n                                    join (select * from attribute_nodes) att_nodes ON n1.nodeid = att_nodes.nodeid\n                            loop\n                                sv_create := sv_create || \n                                    format('\n                                        comment on column %s.%s is ''%s'';\n                                    ',\n                                    sv_name_slug_with_geom,\n                                    n.alias,\n                                    n.description);\n                            end loop;\n\n                    end loop;\n\n                    execute sv_create;\n\n                    success := true;\n\n                    return success;\n                end;\n\n$BODY$;\n",
            state_reverse_sql="drop function __arches_create_spatial_view;",
        ),
        migrations.RunSQL(preserve_legacy_role, migrations.RunSQL.noop),
        # 12773_fix_relational_view_node_naming
        django_migrate_sql.operations.CreateSQL(
            name="__arches_get_node_value_sql",
            sql="\ncreate or replace function __arches_get_node_value_sql(node nodes) returns text as\n$$\ndeclare\n    node_value_sql text;\n    select_sql text = '(t.tiledata->>%L)';\n    datatype text = 'text';\nbegin\n    select_sql = format(select_sql, node.nodeid);\n    if (node.config->>'pgDatatype' is not null) then\n        datatype = node.config->>'pgDatatype';\n    else\n        case node.datatype\n            when 'geojson-feature-collection' then datatype = 'geometry';\n            when 'string' then datatype = 'jsonb';\n            when 'number' then datatype = 'numeric';\n            when 'boolean' then datatype = 'boolean';\n            when 'resource-instance' then datatype = 'jsonb';\n            when 'resource-instance-list' then datatype = 'jsonb';\n            when 'annotation' then datatype = 'jsonb';\n            when 'file-list' then datatype = 'jsonb';\n            when 'url' then datatype = 'jsonb';\n            when 'date' then datatype = 'timestamp';\n            when 'node-value' then datatype = 'uuid';\n            when 'domain-value' then datatype = 'uuid';\n            when 'domain-value-list' then datatype = 'uuid[]';\n            when 'concept' then datatype = 'uuid';\n            when 'concept-list' then datatype = 'uuid[]';\n            else\n                datatype = 'text';\n            end case;\n        end if;\n        case datatype\n            when 'geometry' then\n                 select_sql = format('\n                    st_collect(\n                        array(\n                            select st_transform(geom, 4326) from geojson_geometries\n                            where geojson_geometries.tileid = t.tileid and nodeid = %L\n                        )\n                    )',\n                    node.nodeid\n                );\n            when 'timestamp' then\n                select_sql = format(\n                    'to_date(\n                        t.tiledata->>%L::text,\n                        %L\n                    )',\n                    node.nodeid,\n                    node.config->>'dateFormat'\n                );\n            when 'uuid[]' then\n                select_sql = format('(\n                        CASE\n                            WHEN t.tiledata->>%1$L is null THEN null\n                            ELSE ARRAY(\n                                SELECT jsonb_array_elements_text(\n                                    t.tiledata->%1$L\n                                )::uuid\n                            )\n                        END\n                    )', node.nodeid\n                );\n            else\n                null;\n            end case;\n\n\n        node_value_sql = format(\n            '%s::%s as \"%s\"',\n            select_sql,\n            datatype,\n            node.alias\n        );\n    return node_value_sql;\nend\n$$ language plpgsql volatile;\n",
            reverse_sql="""
create or replace function __arches_get_node_value_sql(node nodes) returns text as
$$
declare
    node_value_sql text;
    select_sql text = '(t.tiledata->>%L)';
    datatype text = 'text';
begin
    select_sql = format(select_sql, node.nodeid);
    if (node.config->>'pgDatatype' is not null) then
        datatype = node.config->>'pgDatatype';
    else
        case node.datatype
            when 'geojson-feature-collection' then datatype = 'geometry';
            when 'string' then datatype = 'jsonb';
            when 'number' then datatype = 'numeric';
            when 'boolean' then datatype = 'boolean';
            when 'resource-instance' then datatype = 'jsonb';
            when 'resource-instance-list' then datatype = 'jsonb';
            when 'annotation' then datatype = 'jsonb';
            when 'file-list' then datatype = 'jsonb';
            when 'url' then datatype = 'jsonb';
            when 'date' then datatype = 'timestamp';
            when 'node-value' then datatype = 'uuid';
            when 'domain-value' then datatype = 'uuid';
            when 'domain-value-list' then datatype = 'uuid[]';
            when 'concept' then datatype = 'uuid';
            when 'concept-list' then datatype = 'uuid[]';
            else
                datatype = 'text';
            end case;
        end if;
        case datatype
            when 'geometry' then
                 select_sql = format('
                    st_collect(
                        array(
                            select st_transform(geom, 4326) from geojson_geometries
                            where geojson_geometries.tileid = t.tileid and nodeid = %L
                        )
                    )',
                    node.nodeid
                );
            when 'timestamp' then
                select_sql = format(
                    'to_date(
                        t.tiledata->>%L::text,
                        %L
                    )',
                    node.nodeid,
                    node.config->>'dateFormat'
                );
            when 'uuid[]' then
                select_sql = format('(
                        CASE
                            WHEN t.tiledata->>%1$L is null THEN null
                            ELSE ARRAY(
                                SELECT jsonb_array_elements_text(
                                    t.tiledata->%1$L
                                )::uuid
                            )
                        END
                    )', node.nodeid
                );
            else
                null;
            end case;


        node_value_sql = format(
            '%s::%s as "%s"',
            select_sql,
            datatype,
            __arches_slugify(node.name)
        );
    return node_value_sql;
end
$$ language plpgsql volatile;
""",
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_slugify",
            sql='\ncreate extension if not exists "unaccent";\n\ncreate or replace function __arches_slugify(\n    "value" text\n) returns text as $$\n    -- removes accents (diacritic signs) from a given string\n    with "unaccented" as (\n        select unaccent("value") as "value"\n    ),\n    -- lowercases the string\n    "lowercase" as (\n        select lower("value") as "value"\n        from "unaccented"\n    ),\n    -- remove single and double quotes\n    "removed_quotes" as (\n        select regexp_replace("value", \'[\'\'"]+\', \'\', \'gi\') as "value"\n        from "lowercase"\n    ),\n    -- replaces anything that\'s not a letter, number, or underscore(\'_\') with an underscore(\'_\')\n    "separated" as (\n        select regexp_replace("value", \'[^a-z0-9_]+\', \'_\', \'gi\') as "value"\n        from "removed_quotes"\n    ),\n    -- trims underscores(\'_\') if they exist on the head or tail of the string\n    "trimmed" as (\n        select regexp_replace(regexp_replace("value", \'_+$\', \'\'), \'^_\', \'\') as "value"\n        from "separated"\n    )\nselect "value"\nfrom "trimmed";\n$$ language sql strict immutable;\n',
            reverse_sql="""
create extension if not exists "unaccent";

create or replace function __arches_slugify(
    "value" text
) returns text as $$
    -- removes accents (diacritic signs) from a given string
    with "unaccented" as (
        select unaccent("value") as "value"
    ),
    -- lowercases the string
    "lowercase" as (
        select lower("value") as "value"
        from "unaccented"
    ),
    -- remove single and double quotes
    "removed_quotes" as (
        select regexp_replace("value", '[''"]+', '', 'gi') as "value"
        from "lowercase"
    ),
    -- replaces anything that's not a letter, number, hyphen('-'), or underscore('_') with an underscore('_')
    "separated" as (
        select regexp_replace("value", '[^a-z0-9_-]+', '_', 'gi') as "value"
        from "removed_quotes"
    ),
    -- trims hyphens('-') if they exist on the head or tail of the string
    "trimmed" as (
        select regexp_replace(regexp_replace("value", '-+$', ''), '^-', '') as "value"
        from "separated"
    )
select "value"
from "trimmed";
$$ language sql strict immutable;
""",
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_create_nodegroup_view",
            sql='\ncreate or replace function __arches_create_nodegroup_view(\n    group_id uuid,\n    view_name text default null,\n    schema_name text default \'public\',\n    parent_name text default \'parenttileid\'\n) returns text as $$\ndeclare\n    creation_sql text;\n    additional_sql text;\n    node public.nodes;\n    parent_group_id uuid;\nbegin\n    if view_name is null then\n        select alias into view_name\n        from nodes where nodeid = group_id;\n    end if;\n\n    creation_sql = format(\n        \'drop view if exists "%1$s"."%2$s";\n        create or replace view "%1$s"."%2$s" as\n            select t.tileid,\n        \',\n        schema_name,\n        view_name\n    );\n\n    additional_sql = format(\'\n        comment on view "%1$s"."%2$s" is %3$L;\n        create trigger %2$s_insert\n            instead of insert or update or delete on "%1$s"."%2$s"\n            for each row\n            execute function __arches_tile_view_update();\n        \',\n        schema_name,\n        view_name,\n        group_id\n    );\n\n    for node in select n.*, d.*\n        from nodes n\n            join d_data_types d on d.datatype = n.datatype\n        where nodegroupid = group_id\n            and d.defaultwidget is not null\n    loop\n        creation_sql = creation_sql || format(\'\n            %s,\',\n            __arches_get_node_value_sql(node)\n        );\n\n        additional_sql = additional_sql || format(\'\n                comment on column "%s"."%s"."%s" is %L;\n            \',\n            schema_name,\n            view_name,\n            node.alias,\n            node.nodeid\n        );\n    end loop;\n\n    select parentnodegroupid into parent_group_id\n    from node_groups where nodegroupid = group_id;\n\n    if parent_group_id is not null then\n        creation_sql = creation_sql || format(\'\n            t.parenttileid as "%s",\n        \', parent_name);\n        additional_sql = additional_sql || format(\'\n            comment on column "%1$s"."%2$s"."%3$s" is %4$L;\n            \',\n            schema_name,\n            view_name,\n            parent_name,\n            \'parenttileid\'\n        );\n    end if;\n\n    creation_sql = creation_sql || format(\'\n            t.resourceinstanceid,\n            t.nodegroupid,\n            e1.transactionid\n        from tiles t\n        left outer join edit_log e1 on (t.tileid = e1.tileinstanceid::uuid)\n        left outer join edit_log e2 on (\n            t.tileid = e2.tileinstanceid::uuid\n            and e1.timestamp < e2.timestamp\n        )\n        where t.nodegroupid = %L\n        and e2.editlogid is null;\',\n        group_id\n    );\n\n    execute creation_sql;\n    execute additional_sql;\n    return format(\'view "%s.%s" created.\', schema_name, view_name);\nend\n$$ language plpgsql volatile;\n',
            reverse_sql="""
create or replace function __arches_create_nodegroup_view(
    group_id uuid,
    view_name text default null,
    schema_name text default 'public',
    parent_name text default 'parenttileid'
) returns text as $$
declare
    creation_sql text;
    additional_sql text;
    node public.nodes;
    parent_group_id uuid;
begin
    if view_name is null then
        select __arches_slugify(name) into view_name
        from nodes where nodeid = group_id;
    end if;

    creation_sql = format(
        'drop view if exists "%1$s"."%2$s";
        create or replace view "%1$s"."%2$s" as
            select t.tileid,
        ',
        schema_name,
        view_name
    );

    additional_sql = format('
        comment on view "%1$s"."%2$s" is %3$L;
        create trigger %2$s_insert
            instead of insert or update or delete on "%1$s"."%2$s"
            for each row
            execute function __arches_tile_view_update();
        ',
        schema_name,
        view_name,
        group_id
    );

    for node in select n.*, d.*
        from nodes n
            join d_data_types d on d.datatype = n.datatype
        where nodegroupid = group_id
            and d.defaultwidget is not null
    loop
        creation_sql = creation_sql || format('
            %s,',
            __arches_get_node_value_sql(node)
        );

        additional_sql = additional_sql || format('
                comment on column "%s"."%s"."%s" is %L;
            ',
            schema_name,
            view_name,
            __arches_slugify(node.name),
            node.nodeid
        );
    end loop;

    select parentnodegroupid into parent_group_id
    from node_groups where nodegroupid = group_id;

    if parent_group_id is not null then
        creation_sql = creation_sql || format('
            t.parenttileid as "%s",
        ', parent_name);
        additional_sql = additional_sql || format('
            comment on column "%1$s"."%2$s"."%3$s" is %4$L;
            ',
            schema_name,
            view_name,
            parent_name,
            'parenttileid'
        );
    end if;

    creation_sql = creation_sql || format('
            t.resourceinstanceid,
            t.nodegroupid,
            e1.transactionid
        from tiles t
        left outer join edit_log e1 on (t.tileid = e1.tileinstanceid::uuid)
        left outer join edit_log e2 on (
            t.tileid = e2.tileinstanceid::uuid
            and e1.timestamp < e2.timestamp
        )
        where t.nodegroupid = %L
        and e2.editlogid is null;',
        group_id
    );

    execute creation_sql;
    execute additional_sql;
    return format('view "%s.%s" created.', schema_name, view_name);
end
$$ language plpgsql volatile;
""",
            dependencies=[("models", "__arches_get_node_value_sql")],
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_create_branch_views",
            sql="\ncreate or replace function __arches_create_branch_views(\n    group_id uuid,\n    schema_name text default 'public',\n    parent_name text default ''\n) returns text as $$\ndeclare\n    view_name text;\n    node record;\nbegin\n    -- create view using __arches_create_nodegroup_view\n    select alias into view_name\n    from nodes\n    where nodeid = group_id;\n\n    perform __arches_create_nodegroup_view(\n        group_id,\n        view_name,\n        schema_name,\n        parent_name\n    );\n\n    -- recursively call __arches_create_branch_views for all child groups\n    for node in select *\n        from node_groups\n        where parentnodegroupid = group_id\n    loop\n        perform __arches_create_branch_views(node.nodegroupid, schema_name, view_name);\n    end loop;\n\n    return format('views created for branch.');\nend\n$$ language plpgsql volatile;\n",
            reverse_sql="""
create or replace function __arches_create_branch_views(
    group_id uuid,
    schema_name text default 'public',
    parent_name text default ''
) returns text as $$
declare
    view_name text;
    node record;
begin
    -- create view using __arches_create_nodegroup_view
    select __arches_slugify(name) into view_name
    from nodes
    where nodeid = group_id;

    perform __arches_create_nodegroup_view(
        group_id,
        view_name,
        schema_name,
        parent_name
    );

    -- recursively call __arches_create_branch_views for all child groups
    for node in select *
        from node_groups
        where parentnodegroupid = group_id
    loop
        perform __arches_create_branch_views(node.nodegroupid, schema_name, view_name);
    end loop;

    return format('views created for branch.');
end
$$ language plpgsql volatile;
""",
            dependencies=[("models", "__arches_create_nodegroup_view")],
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_create_resource_model_views",
            sql='\ncreate or replace function __arches_create_resource_model_views(\n    model_id uuid,\n    schema_name text default null\n) returns text as $$\ndeclare\n    creation_sql text;\n    node record;\nbegin\n    -- create schema and instance view for model\n    if schema_name is null then\n        select __arches_slugify(name->>\'en\') into schema_name\n        from graphs where graphid = model_id;\n    end if;\n\n    creation_sql = format(\n        \'drop schema if exists "%1$s" cascade;\n        create schema "%1$s";\n        create or replace view "%1$s".instances as\n            select r.*, e1.transactionid\n            from resource_instances r\n                left outer join edit_log e1 on (\n                    r.resourceinstanceid = e1.resourceinstanceid::uuid\n                    and e1.tileinstanceid is null\n                )\n                left outer join edit_log e2 on (\n                    r.resourceinstanceid = e2.resourceinstanceid::uuid\n                    and e2.tileinstanceid is null\n                    and e1.timestamp < e2.timestamp\n                )\n            where e2.editlogid is null\n            and r.graphid = %2$L;\n        comment on view "%1$s".instances is %2$L;\n        create trigger %1$s_insert\n            instead of insert or update or delete on "%1$s".instances\n            for each row\n            execute function __arches_instance_view_update();\n        \',\n        schema_name,\n        model_id\n    );\n    execute creation_sql;\n\n    -- iterate over top nodes and create views for each branch\n    for node in select *\n        from nodes n\n        join node_groups g on g.nodegroupid = n.nodegroupid\n        where n.nodeid = n.nodegroupid\n        and g.parentnodegroupid is null\n        and graphid = model_id\n    loop\n        perform __arches_create_branch_views(node.nodeid, schema_name, \'\');\n    end loop;\n\n    return format(\'schema "%s" created for resource model.\', schema_name);\nend\n$$ language plpgsql volatile;\n',
            reverse_sql="""
create or replace function __arches_create_resource_model_views(
    model_id uuid,
    schema_name text default null
) returns text as $$
declare
    creation_sql text;
    node record;
begin
    -- create schema and instance view for model
    if schema_name is null then
        select __arches_slugify(name->>'en') into schema_name
        from graphs where graphid = model_id;
    end if;

    creation_sql = format(
        'drop schema if exists "%1$s" cascade;
        create schema "%1$s";
        create or replace view "%1$s".instances as
            select r.*, e1.transactionid
            from resource_instances r
                left outer join edit_log e1 on (
                    r.resourceinstanceid = e1.resourceinstanceid::uuid
                    and e1.tileinstanceid is null
                )
                left outer join edit_log e2 on (
                    r.resourceinstanceid = e2.resourceinstanceid::uuid
                    and e2.tileinstanceid is null
                    and e1.timestamp < e2.timestamp
                )
            where e2.editlogid is null
            and r.graphid = %2$L;
        comment on view "%1$s".instances is %2$L;
        create trigger %1$s_insert
            instead of insert or update or delete on "%1$s".instances
            for each row
            execute function __arches_instance_view_update();
        ',
        schema_name,
        model_id
    );
    execute creation_sql;

    -- iterate over top nodes and create views for each branch
    for node in select *
        from nodes n
        join node_groups g on g.nodegroupid = n.nodegroupid
        where n.nodeid = n.nodegroupid
        and g.parentnodegroupid is null
        and graphid = model_id
    loop
        perform __arches_create_branch_views(node.nodeid, schema_name, '');
    end loop;

    return format('schema "%s" created for resource model.', schema_name);
end
$$ language plpgsql volatile;
""",
            dependencies=[
                ("models", "__arches_create_branch_views"),
                ("models", "__arches_slugify"),
            ],
        ),
        migrations.RunPython(slugify_node_aliases, migrations.RunPython.noop),
        # 12946_refresh_transaction_resource_relationships
        # A new function, so a plain CreateSQL: it executes the SQL and records
        # the item in migration state. The SeparateDatabaseAndState dance in
        # 12586/12343 is only for adopting functions that predate migrate_sql.
        django_migrate_sql.operations.CreateSQL(
            name="__arches_refresh_transaction_resource_relationships",
            sql=format_file_into_sql(
                "__arches_refresh_transaction_resource_relationships.sql",
                "sql/functions",
            ),
            reverse_sql=(
                "drop function __arches_refresh_transaction_resource_relationships;"
            ),
        ),
        # 12946_arches_json_importer
        migrations.RunPython(
            add_arches_json_importer_module, remove_arches_json_importer_module
        ),
        # 12903_relationship_source_node_config
        migrations.RunSQL(update_node_configs, reverse_node_configs),
        migrations.RunPython(update_published_graphs, reverse_published_graphs),
        migrations.RunSQL(update_tile_data, reverse_tile_data),
        migrations.RunSQL(update_relationship_function, reverse_relationship_function),
        migrations.RunSQL(update_refresh_function, reverse_refresh_function),
        # 12751_widget_uneditable_config
        # no reverse: a leftover "uneditable": false is the default value and is
        # ignored by widgets that don't read it.
        migrations.RunPython(add_uneditable_to_widgets, migrations.RunPython.noop),
        # 13002_tile_and_resource_row_metadata
        # The id columns' defaults reference these, so they come first.
        django_migrate_sql.operations.CreateSQL(
            name="resource_instances_id_seq",
            sql="\ncreate sequence if not exists resource_instances_id_seq as bigint;\n",
            reverse_sql="drop sequence if exists resource_instances_id_seq;",
        ),
        django_migrate_sql.operations.CreateSQL(
            name="tiles_id_seq",
            sql="\ncreate sequence if not exists tiles_id_seq as bigint;\n",
            reverse_sql="drop sequence if exists tiles_id_seq;",
        ),
        migrations.AddField(
            model_name="resourceinstance",
            name="id",
            field=arches.app.models.fields.database_managed_fields.NonPrimaryIdentityField(
                sequence_name="resource_instances_id_seq"
            ),
        ),
        migrations.AlterField(
            model_name="resourceinstance",
            name="createdtime",
            field=arches.app.models.fields.database_managed_fields.DatabaseTimestampField(),
        ),
        migrations.AddField(
            model_name="resourceinstance",
            name="last_updated",
            field=arches.app.models.fields.database_managed_fields.DatabaseTimestampField(),
        ),
        migrations.AddField(
            model_name="tilemodel",
            name="id",
            field=arches.app.models.fields.database_managed_fields.NonPrimaryIdentityField(
                sequence_name="tiles_id_seq"
            ),
        ),
        migrations.AddField(
            model_name="tilemodel",
            name="createdtime",
            field=arches.app.models.fields.database_managed_fields.DatabaseTimestampField(),
        ),
        migrations.AddField(
            model_name="tilemodel",
            name="last_updated",
            field=arches.app.models.fields.database_managed_fields.DatabaseTimestampField(),
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_manage_row_metadata",
            sql="\n-- id, createdtime and last_updated are owned by the database, regardless of\n-- whether a row arrives via the ORM, raw SQL (e.g. the ETL loaders), or COPY.\n--   INSERT: always assigned here; any supplied values are discarded, so ids\n--           stay in insertion order (keyset paging relies on it) and\n--           timestamps can't be backdated. Loads that must keep original\n--           values (e.g. pg_restore --data-only, historical migrations) need\n--           the trigger bypassed (session_replication_role = replica or\n--           ALTER TABLE ... DISABLE TRIGGER), followed by\n--           `SELECT setval('tiles_id_seq', (SELECT max(id) FROM tiles));`\n--   UPDATE: id and createdtime can never change; last_updated is bumped only\n--           when some other column actually changed, so blind re-saves are\n--           no-ops.\n-- TG_ARGV[0] is the sequence that supplies the table's ids.\ncreate or replace function __arches_manage_row_metadata()\nreturns trigger as $$\nbegin\n    if tg_op = 'INSERT' then\n        new.id := nextval(tg_argv[0]::regclass);\n        new.createdtime := statement_timestamp();\n        new.last_updated := statement_timestamp();\n        return new;\n    end if;\n\n    new.id := old.id;\n    new.createdtime := old.createdtime;\n    new.last_updated := old.last_updated;\n    if new is distinct from old then\n        new.last_updated := statement_timestamp();\n    end if;\n    return new;\nend;\n$$ language plpgsql;\n",
            reverse_sql="drop function __arches_manage_row_metadata;",
        ),
        django_migrate_sql.operations.CreateSQL(
            name="__arches_manage_row_metadata_trigger",
            sql="\n-- See __arches_manage_row_metadata(); each table passes its own id sequence.\ncreate trigger __arches_manage_row_metadata_trigger\n    before insert or update on resource_instances\n    for each row\n    execute function __arches_manage_row_metadata('resource_instances_id_seq');\n\ncreate trigger __arches_manage_row_metadata_trigger\n    before insert or update on tiles\n    for each row\n    execute function __arches_manage_row_metadata('tiles_id_seq');\n",
            reverse_sql=(
                "drop trigger if exists __arches_manage_row_metadata_trigger"
                " on resource_instances;"
                "drop trigger if exists __arches_manage_row_metadata_trigger on tiles;"
            ),
            dependencies=[
                ("models", "__arches_manage_row_metadata"),
                ("models", "resource_instances_id_seq"),
                ("models", "tiles_id_seq"),
            ],
        ),
        # 13064_reference_datatype_relational_views
        django_migrate_sql.operations.AlterSQL(
            name="__arches_get_node_value_sql",
            sql="\ncreate or replace function __arches_get_node_value_sql(node nodes) returns text as\n$$\ndeclare\n    node_value_sql text;\n    select_sql text = '(t.tiledata->>%L)';\n    datatype text = 'text';\nbegin\n    select_sql = format(select_sql, node.nodeid);\n    if (node.config->>'pgDatatype' is not null) then\n        datatype = node.config->>'pgDatatype';\n    else\n        case node.datatype\n            when 'geojson-feature-collection' then datatype = 'geometry';\n            when 'string' then datatype = 'jsonb';\n            when 'number' then datatype = 'numeric';\n            when 'boolean' then datatype = 'boolean';\n            when 'resource-instance' then datatype = 'jsonb';\n            when 'resource-instance-list' then datatype = 'jsonb';\n            when 'annotation' then datatype = 'jsonb';\n            when 'file-list' then datatype = 'jsonb';\n            when 'url' then datatype = 'jsonb';\n            when 'date' then datatype = 'timestamp';\n            when 'node-value' then datatype = 'uuid';\n            when 'domain-value' then datatype = 'uuid';\n            when 'domain-value-list' then datatype = 'uuid[]';\n            when 'concept' then datatype = 'uuid';\n            when 'concept-list' then datatype = 'uuid[]';\n            when 'reference' then datatype = 'jsonb';\n            else\n                datatype = 'text';\n            end case;\n        end if;\n        case datatype\n            when 'geometry' then\n                 select_sql = format('\n                    st_collect(\n                        array(\n                            select st_transform(geom, 4326) from geojson_geometries\n                            where geojson_geometries.tileid = t.tileid and nodeid = %L\n                        )\n                    )',\n                    node.nodeid\n                );\n            when 'timestamp' then\n                select_sql = format(\n                    'to_date(\n                        t.tiledata->>%L::text,\n                        %L\n                    )',\n                    node.nodeid,\n                    node.config->>'dateFormat'\n                );\n            when 'uuid[]' then\n                select_sql = format('(\n                        CASE\n                            WHEN t.tiledata->>%1$L is null THEN null\n                            ELSE ARRAY(\n                                SELECT jsonb_array_elements_text(\n                                    t.tiledata->%1$L\n                                )::uuid\n                            )\n                        END\n                    )', node.nodeid\n                );\n            else\n                null;\n            end case;\n\n\n        node_value_sql = format(\n            '%s::%s as \"%s\"',\n            select_sql,\n            datatype,\n            node.alias\n        );\n    return node_value_sql;\nend\n$$ language plpgsql volatile;\n",
            reverse_sql="\ncreate or replace function __arches_get_node_value_sql(node nodes) returns text as\n$$\ndeclare\n    node_value_sql text;\n    select_sql text = '(t.tiledata->>%L)';\n    datatype text = 'text';\nbegin\n    select_sql = format(select_sql, node.nodeid);\n    if (node.config->>'pgDatatype' is not null) then\n        datatype = node.config->>'pgDatatype';\n    else\n        case node.datatype\n            when 'geojson-feature-collection' then datatype = 'geometry';\n            when 'string' then datatype = 'jsonb';\n            when 'number' then datatype = 'numeric';\n            when 'boolean' then datatype = 'boolean';\n            when 'resource-instance' then datatype = 'jsonb';\n            when 'resource-instance-list' then datatype = 'jsonb';\n            when 'annotation' then datatype = 'jsonb';\n            when 'file-list' then datatype = 'jsonb';\n            when 'url' then datatype = 'jsonb';\n            when 'date' then datatype = 'timestamp';\n            when 'node-value' then datatype = 'uuid';\n            when 'domain-value' then datatype = 'uuid';\n            when 'domain-value-list' then datatype = 'uuid[]';\n            when 'concept' then datatype = 'uuid';\n            when 'concept-list' then datatype = 'uuid[]';\n            else\n                datatype = 'text';\n            end case;\n        end if;\n        case datatype\n            when 'geometry' then\n                 select_sql = format('\n                    st_collect(\n                        array(\n                            select st_transform(geom, 4326) from geojson_geometries\n                            where geojson_geometries.tileid = t.tileid and nodeid = %L\n                        )\n                    )',\n                    node.nodeid\n                );\n            when 'timestamp' then\n                select_sql = format(\n                    'to_date(\n                        t.tiledata->>%L::text,\n                        %L\n                    )',\n                    node.nodeid,\n                    node.config->>'dateFormat'\n                );\n            when 'uuid[]' then\n                select_sql = format('(\n                        CASE\n                            WHEN t.tiledata->>%1$L is null THEN null\n                            ELSE ARRAY(\n                                SELECT jsonb_array_elements_text(\n                                    t.tiledata->%1$L\n                                )::uuid\n                            )\n                        END\n                    )', node.nodeid\n                );\n            else\n                null;\n            end case;\n\n\n        node_value_sql = format(\n            '%s::%s as \"%s\"',\n            select_sql,\n            datatype,\n            node.alias\n        );\n    return node_value_sql;\nend\n$$ language plpgsql volatile;\n",
            state_reverse_sql="drop function __arches_get_node_value_sql;",
        ),
        django_migrate_sql.operations.AlterSQL(
            name="__arches_get_node_display_value",
            sql="\nCREATE OR REPLACE FUNCTION public.__arches_get_node_display_value(\n    in_tiledata jsonb,\n    in_nodeid uuid,\n    language_id text DEFAULT 'en')\n    RETURNS text\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE PARALLEL UNSAFE\nAS $BODY$\n    declare\n        display_value   text := '';\n        in_node_type    text;\n        in_node_config  json;\n    begin\n        if in_nodeid is null or in_nodeid is null then\n            return '<invalid_nodeid>';\n        end if;\n\n        if in_tiledata is null then\n            return '';\n        end if;\n\n        select n.datatype, n.config\n        into in_node_type, in_node_config\n        from nodes n where nodeid = in_nodeid::uuid;\n\n        if in_node_type in ('semantic', 'geojson-feature-collection', 'annotation') then\n            return 'unsupported node type (' || in_node_type || ')';\n        end if;\n\n        if in_node_type is null then\n            return '';\n        end if;\n\n        case in_node_type\n            when 'string' then\n                display_value := ((in_tiledata -> in_nodeid::text) -> language_id) ->> 'value';\n            when 'concept' then\n                display_value := __arches_get_concept_label((in_tiledata ->> in_nodeid::text)::uuid);\n            when 'concept-list' then\n                display_value := __arches_get_concept_list_label(in_tiledata -> in_nodeid::text);\n            when 'edtf' then\n                display_value := (in_tiledata ->> in_nodeid::text);\n            when 'file-list' then\n                display_value := __arches_get_file_list_label(in_tiledata -> in_nodeid::text, language_id);\n            when 'domain-value' then\n                display_value := __arches_get_domain_label((in_tiledata ->> in_nodeid::text)::uuid, in_nodeid, language_id);\n            when 'domain-value-list' then\n                display_value := __arches_get_domain_list_label(in_tiledata -> in_nodeid::text, in_nodeid, language_id);\n            when 'url' then\n                display_value := ((in_tiledata -> in_nodeid::text)::jsonb ->> 'url');\n            when 'node-value' then\n                display_value := __arches_get_nodevalue_label((in_tiledata -> in_nodeid::text)::uuid, in_nodeid, language_id);\n            when 'resource-instance' then\n                display_value := __arches_get_resourceinstance_label(in_tiledata -> in_nodeid::text, 'name', language_id);\n            when 'resource-instance-list' then\n                display_value := __arches_get_resourceinstance_list_label(in_tiledata -> in_nodeid::text, 'name', language_id);\n            when 'reference' then\n                select coalesce(string_agg(reference_label, ', '), '')\n                into display_value\n                from jsonb_array_elements_text(\n                    __arches_controlled_lists_get_reference_label_list(in_tiledata -> in_nodeid::text, language_id)\n                ) as reference_label;\n            else\n                display_value := (in_tiledata ->> in_nodeid::text)::text;\n\n            end case;\n\n        return display_value;\n    end;\n$BODY$;\n",
            reverse_sql="\nCREATE OR REPLACE FUNCTION public.__arches_get_node_display_value(\n    in_tiledata jsonb,\n    in_nodeid uuid,\n    language_id text DEFAULT 'en')\n    RETURNS text\n    LANGUAGE 'plpgsql'\n    COST 100\n    VOLATILE PARALLEL UNSAFE\nAS $BODY$\n    declare\n        display_value   text := '';\n        in_node_type    text;\n        in_node_config  json;\n    begin\n        if in_nodeid is null or in_nodeid is null then\n            return '<invalid_nodeid>';\n        end if;\n\n        if in_tiledata is null then\n            return '';\n        end if;\n\n        select n.datatype, n.config\n        into in_node_type, in_node_config\n        from nodes n where nodeid = in_nodeid::uuid;\n\n        if in_node_type in ('semantic', 'geojson-feature-collection', 'annotation') then\n            return 'unsupported node type (' || in_node_type || ')';\n        end if;\n\n        if in_node_type is null then\n            return '';\n        end if;\n\n        case in_node_type\n            when 'string' then\n                display_value := ((in_tiledata -> in_nodeid::text) -> language_id) ->> 'value';\n            when 'concept' then\n                display_value := __arches_get_concept_label((in_tiledata ->> in_nodeid::text)::uuid);\n            when 'concept-list' then\n                display_value := __arches_get_concept_list_label(in_tiledata -> in_nodeid::text);\n            when 'edtf' then\n                display_value := (in_tiledata ->> in_nodeid::text);\n            when 'file-list' then\n                display_value := __arches_get_file_list_label(in_tiledata -> in_nodeid::text, language_id);\n            when 'domain-value' then\n                display_value := __arches_get_domain_label((in_tiledata ->> in_nodeid::text)::uuid, in_nodeid, language_id);\n            when 'domain-value-list' then\n                display_value := __arches_get_domain_list_label(in_tiledata -> in_nodeid::text, in_nodeid, language_id);\n            when 'url' then\n                display_value := ((in_tiledata -> in_nodeid::text)::jsonb ->> 'url');\n            when 'node-value' then\n                display_value := __arches_get_nodevalue_label((in_tiledata -> in_nodeid::text)::uuid, in_nodeid, language_id);\n            when 'resource-instance' then\n                display_value := __arches_get_resourceinstance_label(in_tiledata -> in_nodeid::text, 'name', language_id);\n            when 'resource-instance-list' then\n                display_value := __arches_get_resourceinstance_list_label(in_tiledata -> in_nodeid::text, 'name', language_id);\n            else\n                display_value := (in_tiledata ->> in_nodeid::text)::text;\n\n            end case;\n\n        return display_value;\n    end;\n$BODY$;\n",
            state_reverse_sql="drop function __arches_get_node_display_value;",
        ),
        # 13155_role_permissions
        migrations.AlterModelOptions(
            name="resourceinstance",
            options={
                "managed": True,
                "permissions": (
                    ("no_access_to_resourceinstance", "No Access"),
                    ("edit_resources", "Can use the resource editor"),
                    ("export_resources", "Can export search results"),
                    ("edit_system_settings", "Can edit system settings"),
                    ("review_resources", "Can review provisional edits"),
                ),
            },
        ),
        migrations.AlterModelOptions(
            name="spatialview",
            options={
                "managed": True,
                "permissions": (
                    (
                        "manage_application",
                        "Can administer map layers, spatial views and user preferences",
                    ),
                ),
            },
        ),
        migrations.AlterModelOptions(
            name="graphmodel",
            options={
                "managed": True,
                "permissions": (("manage_graphs", "Can use the Arches Designer"),),
            },
        ),
        migrations.AlterModelOptions(
            name="concept",
            options={
                "managed": True,
                "permissions": (
                    (
                        "manage_rdm",
                        "Can manage the Reference Data Manager and controlled lists",
                    ),
                ),
            },
        ),
        migrations.RunPython(grant_role_permissions, remove_role_permissions),
        # 12587_remove_empty_node_default_values
        migrations.RunPython(
            remove_empty_node_default_values, migrations.RunPython.noop
        ),
    ]
