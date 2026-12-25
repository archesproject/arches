import math
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4
from django.contrib.auth.models import User
from django.contrib.gis.geos import GEOSGeometry
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.core import management
from django.test.utils import captured_stdout

from arches.app.models.models import Node, Widget
from arches.extensions.querysets.utils.tests import GraphTestCase
from arches.extensions.vue_components.models import WidgetMapping
from arches.extensions.vue_components.utils.geo_utils import GeoUtils
from arches.extensions.vue_components.utils.external_domain import (
    EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT,
    is_external_domain_datatype,
)
from arches.extensions.vue_components.utils.widget_configs import widget_component
from arches.extensions.vue_components.utils.widget_synchronizer import (
    WidgetSynchronizer,
)

from tests.base_test import ArchesTestCase
from arches.extensions.vue_components.views.api import map as map_api


class WidgetSynchronizerTestCase(TestCase):
    def setUp(self):
        self.dummy_widget_0 = Widget.objects.create(
            widgetid=uuid4(),
            name="dummy-widget",
            component="views/components/widgets/dummy",
            helptext=None,
            datatype="string",
            defaultconfig={"defaultValue": None},
        )

        self.dummy_widget_1 = Widget.objects.create(
            widgetid=uuid4(),
            name="another-widget",
            component="views/components/widgets/another",
            helptext=None,
            datatype="string",
            defaultconfig={"defaultValue": None},
        )

    def tearDown(self):
        WidgetMapping.objects.filter(
            widget__in=[self.dummy_widget_0, self.dummy_widget_1]
        ).delete()
        self.dummy_widget_0.delete()
        self.dummy_widget_1.delete()
        super().tearDown()

    def test_check_for_missing_mappings(self):
        self.assertFalse(
            WidgetMapping.objects.filter(
                widget_id__in=[
                    self.dummy_widget_0.widgetid,
                    self.dummy_widget_1.widgetid,
                ]
            ).exists()
        )
        widgets_without_mappings = WidgetSynchronizer().check_for_missing_mappings()
        self.assertIn(self.dummy_widget_0.widgetid, widgets_without_mappings)
        self.assertIn(self.dummy_widget_1.widgetid, widgets_without_mappings)

    def test_check_for_missing_mappings_skips_external_domain_widgets(self):
        self.assertNotIn(
            Widget.objects.get(name="language-widget").widgetid,
            WidgetSynchronizer().check_for_missing_mappings(),
        )

    def test_add_mapping(self):
        self.assertFalse(
            WidgetMapping.objects.filter(
                widget_id__in=[
                    self.dummy_widget_0.widgetid,
                    self.dummy_widget_1.widgetid,
                ]
            ).exists()
        )
        synchronizer = WidgetSynchronizer()
        expected_component_path_0 = (
            "arches_vue_components/widgets/DummyWidget/DummyWidget.vue"
        )

        mapping_0 = synchronizer.add_mapping(
            self.dummy_widget_0.name,
            expected_component_path_0,
        )

        self.assertIsNotNone(mapping_0)
        self.assertEqual(mapping_0.widget, self.dummy_widget_0)
        self.assertEqual(mapping_0.component, expected_component_path_0)

    def test_validate(self):
        with captured_stdout() as stdout:
            management.call_command("validate", "--codes", "2001", "--verbosity", "2")
            output = stdout.getvalue()
            self.assertIn(
                "Widgets without a mapping to an Arches Vue Components Vue component",
                output,
            )


class EnsureAbsoluteTileURLsTests(SimpleTestCase):
    """Tile paths reach this code from reverse(), so they always begin with a
    slash, while PUBLIC_SERVER_ADDRESS conventionally ends with one. The two
    have to be reconciled rather than concatenated: "//en/mvt/..." matches no
    URLconf, so the map silently serves no tiles."""

    TILE_PATH = "/en/mvt/{}/{{z}}/{{x}}/{{y}}.pbf".format(uuid4())

    @staticmethod
    def stub_settings(public_server_address):
        """Stand-in for the whole settings object rather than patching an
        attribute on it"""
        return mock.patch.object(
            map_api,
            "settings",
            SimpleNamespace(PUBLIC_SERVER_ADDRESS=public_server_address),
        )

    def make_absolute(self, public_server_address, tiles):
        source = {"type": "vector", "tiles": tiles}
        with self.stub_settings(public_server_address):
            map_api.MapDataAPI._ensure_absolute_tile_urls(source)
        return source["tiles"]

    def test_slash_on_both_sides_yields_one_slash(self):
        self.assertEqual(
            self.make_absolute("http://localhost:8000/", [self.TILE_PATH]),
            ["http://localhost:8000" + self.TILE_PATH],
        )

    def test_address_without_trailing_slash(self):
        self.assertEqual(
            self.make_absolute("http://localhost:8000", [self.TILE_PATH]),
            ["http://localhost:8000" + self.TILE_PATH],
        )

    def test_z_x_y_placeholders_are_preserved(self):
        (tile_url,) = self.make_absolute("http://localhost:8000/", [self.TILE_PATH])
        self.assertTrue(tile_url.endswith("/{z}/{x}/{y}.pbf"))

    def test_script_prefix_is_not_duplicated(self):
        # Under FORCE_SCRIPT_NAME, reverse() already includes the prefix, so
        # the address's copy of it must not be prepended a second time.
        self.assertEqual(
            self.make_absolute(
                "https://example.org/arches/", ["/arches/en/mvt/0/0/0.pbf"]
            ),
            ["https://example.org/arches/en/mvt/0/0/0.pbf"],
        )

    def test_already_absolute_urls_are_left_alone(self):
        absolute = "https://tiles.example.org/en/mvt/0/0/0.pbf"
        self.assertEqual(
            self.make_absolute("http://localhost:8000/", [absolute]), [absolute]
        )

    def test_empty_tiles_list_is_left_alone(self):
        self.assertEqual(self.make_absolute("http://localhost:8000/", []), [])

    def test_source_without_tiles_is_left_alone(self):
        source = {"type": "raster"}
        with self.stub_settings("http://localhost:8000/"):
            map_api.MapDataAPI._ensure_absolute_tile_urls(source)
        self.assertEqual(source, {"type": "raster"})


class CardXNodeXWidgetPermissionTests(GraphTestCase):
    def get_with_permissions(
        self, url_name, url_kwargs, readable_nodegroups, writable_nodegroups=()
    ):
        def nodegroups_by_perm(user, perm):
            if perm == "models.write_nodegroup":
                return [nodegroup.pk for nodegroup in writable_nodegroups]
            return [nodegroup.pk for nodegroup in readable_nodegroups]

        def user_has_perm(user, perm, obj=None):
            return perm == "read_nodegroup" and obj in readable_nodegroups

        with (
            mock.patch(
                "arches.extensions.vue_components.views.api.card_x_node_x_widget.get_nodegroups_by_perm",
                side_effect=nodegroups_by_perm,
            ),
            mock.patch.object(
                User, "has_perm", autospec=True, side_effect=user_has_perm
            ),
        ):
            return self.client.get(
                reverse(f"arches_vue_components:{url_name}", kwargs=url_kwargs)
            )

    def test_node_and_nodegroup_widgets_require_read_permission(self):
        for url_name, url_kwargs in (
            (
                "api-card-x-node-x-widget-list-from-nodegroup",
                {"graph_slug": "datatype_lookups", "nodegroup_alias": "datatypes_n"},
            ),
            (
                "api-card-x-node-x-widget",
                {
                    "graph_slug": "datatype_lookups",
                    "node_alias": "non_localized_string_alias_n",
                },
            ),
        ):
            for readable_nodegroup, expected_status_code in (
                (self.nodegroup_1, 403),
                (self.nodegroup_n, 200),
            ):
                with self.subTest(
                    url_name=url_name, expected_status_code=expected_status_code
                ):
                    response = self.get_with_permissions(
                        url_name, url_kwargs, readable_nodegroups=[readable_nodegroup]
                    )
                    self.assertEqual(response.status_code, expected_status_code)

    def test_widget_node_includes_its_default_value(self):
        response = self.get_with_permissions(
            "api-card-x-node-x-widget",
            {
                "graph_slug": "datatype_lookups",
                "node_alias": "non_localized_string_alias_n",
            },
            readable_nodegroups=[self.nodegroup_n],
        )

        self.assertEqual(
            response.json()["node"]["config"]["defaultValue"],
            self.default_vals_by_datatype["non-localized-string"],
        )

    def test_graph_widgets_cover_readable_nodegroups_and_mark_writable_ones(self):
        response = self.get_with_permissions(
            "api-card-x-node-x-widget-list-from-graph",
            {"graph_slug": "datatype_lookups"},
            readable_nodegroups=[self.nodegroup_1, self.nodegroup_1_n_child],
            writable_nodegroups=[self.nodegroup_1_n_child],
        )
        nodegroups_by_alias = response.json()

        self.assertEqual(
            set(nodegroups_by_alias), {"datatypes_1", "datatypes_1_n_child"}
        )
        self.assertFalse(nodegroups_by_alias["datatypes_1"]["is_writable"])
        self.assertTrue(nodegroups_by_alias["datatypes_1_n_child"]["is_writable"])


class ExternalDomainWidgetComponentTests(TestCase):
    def test_unmapped_external_domain_widget_uses_generic_component(self):
        widget = Widget.objects.get(name="language-widget")
        self.assertEqual(
            widget_component(widget),
            EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT,
        )

    def test_mapping_takes_precedence_over_generic_component(self):
        widget = Widget.objects.get(name="language-widget")
        WidgetMapping.objects.create(widget=widget, component="custom/Widget.vue")
        widget.refresh_from_db()
        self.assertEqual(widget_component(widget), "custom/Widget.vue")

    def test_datatype_that_fails_to_load_is_not_external_domain(self):
        with (
            mock.patch(
                "arches.app.datatypes.datatypes.DataTypeFactory.get_instance",
                side_effect=RuntimeError("broken plugin"),
            ),
            self.assertLogs(
                "arches.extensions.vue_components.utils.external_domain", "WARNING"
            ),
        ):
            self.assertFalse(is_external_domain_datatype("language"))


class ClusterResourcesAPITests(ArchesTestCase):
    NODE = SimpleNamespace(nodeid=uuid4(), nodegroup=None)
    PERMITTED_ID = str(uuid4())
    RESTRICTED_ID = str(uuid4())

    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password="admin")
        node_lookup = mock.patch.object(Node.objects, "select_related")
        node_lookup.start().return_value.get.return_value = self.NODE
        self.addCleanup(node_lookup.stop)

    def get_permitted_cluster_resources(self, filtered_instances):
        with (
            mock.patch(
                "arches.extensions.vue_components.views.api.map.GeoUtils.get_resource_ids_within_extent",
                return_value=[self.PERMITTED_ID, self.RESTRICTED_ID],
            ),
            mock.patch(
                "arches.extensions.vue_components.views.api.map.get_filtered_instances",
                return_value=filtered_instances,
            ),
        ):
            return self.client.get(
                reverse("arches_vue_components:api-cluster-resources"),
                {"nodeid": str(self.NODE.nodeid), "extent": "{}"},
            )

    def test_excludes_restricted_resources(self):
        response = self.get_permitted_cluster_resources((False, [self.RESTRICTED_ID]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resourceinstanceids"], [self.PERMITTED_ID])

    def test_keeps_only_exclusively_permitted_resources(self):
        response = self.get_permitted_cluster_resources((True, [self.PERMITTED_ID]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resourceinstanceids"], [self.PERMITTED_ID])


MEAN_EARTH_RADIUS_METERS = 6371008.8


def great_circle_meters(lon_a, lat_a, lon_b, lat_b):
    lat_a_rad, lat_b_rad = math.radians(lat_a), math.radians(lat_b)
    half_dlat = math.radians(lat_b - lat_a) / 2
    half_dlon = math.radians(lon_b - lon_a) / 2
    haversine = (
        math.sin(half_dlat) ** 2
        + math.cos(lat_a_rad) * math.cos(lat_b_rad) * math.sin(half_dlon) ** 2
    )
    return 2 * MEAN_EARTH_RADIUS_METERS * math.asin(math.sqrt(haversine))


class AntimeridianGeoUtilsTests(TestCase):
    BOX_ACROSS_ANTIMERIDIAN = GEOSGeometry(
        "POLYGON((160 -40, 200 -40, 200 60, 160 60, 160 -40))", srid=4326
    )

    def test_normalize_to_world_splits_a_box_drawn_across_the_antimeridian(self):
        normalized = GeoUtils().normalize_to_world(self.BOX_ACROSS_ANTIMERIDIAN)

        self.assertEqual(normalized.geom_type, "MultiPolygon")
        self.assertEqual(normalized.extent, (-180, -40, 180, 60))
        self.assertAlmostEqual(normalized.area, self.BOX_ACROSS_ANTIMERIDIAN.area)
        self.assertTrue(normalized.intersects(GEOSGeometry("POINT(-170 0)", srid=4326)))

    def test_buffer_touching_the_antimeridian_matches_the_same_buffer_elsewhere(
        self,
    ):
        geo_utils = GeoUtils()
        at_antimeridian = geo_utils.buffer_geometry(
            GEOSGeometry(
                "POLYGON((170 -10, 180 -10, 180 10, 170 10, 170 -10))", srid=4326
            ),
            50000,
        )
        at_prime_meridian = geo_utils.buffer_geometry(
            GEOSGeometry("POLYGON((0 -10, 10 -10, 10 10, 0 10, 0 -10))", srid=4326),
            50000,
        )

        self.assertAlmostEqual(at_antimeridian.area, at_prime_meridian.area, places=6)

    def assert_buffer_reaches(self, buffered, centre, distance_meters):
        """
        Each corner of the buffer is the distance from the centre in true
        meters. The sphere this measures on differs from the WGS84 ellipsoid
        by up to about half a percent, and the buffer's polygon cuts inside
        its circle, so a percent of leeway.
        """
        polygons = (
            list(buffered) if buffered.geom_type == "MultiPolygon" else [buffered]
        )
        for polygon in polygons:
            for lon, lat in polygon.exterior_ring.coords:
                reach = great_circle_meters(centre.x, centre.y, lon, lat)
                self.assertAlmostEqual(reach / distance_meters, 1, delta=0.01)

    def test_buffer_reaches_its_distance_far_from_the_equator(self):
        # Buffered in Web Mercator, this reached half the distance: at 60
        # degrees a Mercator meter is half a true meter
        centre = GEOSGeometry("POINT(10 60)", srid=4326)

        buffered = GeoUtils().buffer_geometry(centre, 2000)

        self.assert_buffer_reaches(buffered, centre, 2000)

    def test_buffer_reaches_its_distance_across_the_antimeridian(self):
        centre = GEOSGeometry("POINT(179.99 60)", srid=4326)

        buffered = GeoUtils().buffer_geometry(centre, 2000)

        self.assertEqual(buffered.geom_type, "MultiPolygon")
        self.assert_buffer_reaches(buffered, centre, 2000)
