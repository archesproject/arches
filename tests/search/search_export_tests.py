import os
import glob
import uuid
import csv
import io
import os
import time
from base64 import b64encode
from http import HTTPStatus
from pathlib import Path
from arches.app.models import models
from arches.app.models.graph import Graph
from arches.app.models.tile import Tile
from arches.app.models.resource import Resource
from arches.app.search.elasticsearch_dsl_builder import Query
from arches.app.search.mappings import TERMS_INDEX, CONCEPTS_INDEX, RESOURCES_INDEX
from arches.app.search.search_engine_factory import SearchEngineFactory
from arches.app.search.search_export import SearchResultsExporter
from arches.app.utils.skos import SKOSReader

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import override_settings
from django.test.client import RequestFactory
from django.urls import get_script_prefix, reverse, set_script_prefix
from guardian.shortcuts import assign_perm

from arches.app.views.api import SearchExport
from tests.base_test import ArchesTestCase
from tests.utils.search_test_utils import sync_es

# these tests can be run from the command line via
# python manage.py test tests.search.search_export_tests --settings="tests.test_settings"


class SearchExportTests(ArchesTestCase):
    graph_fixtures = ["Search Test Model"]

    search_model_graphid = "d291a445-fa5f-11e6-afa8-14109fd34195"
    search_model_cultural_period_nodeid = "7a182580-fa60-11e6-96d1-14109fd34195"
    search_model_cultural_period_nodename = "Cultural Period Concept"
    search_model_name_nodeid = "2fe14de3-fa61-11e6-897b-14109fd34195"

    def setUp(self):
        super().setUp()
        se = SearchEngineFactory().create()
        sync_es(se)

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        se = SearchEngineFactory().create()
        q = Query(se=se)
        for indexname in [TERMS_INDEX, CONCEPTS_INDEX, RESOURCES_INDEX]:
            q.delete(index=indexname, refresh=True)
        cls.factory = RequestFactory()

        cls.user = User.objects.create_user(
            "unprivileged_user", "unprivileged_user@test.com", "test"
        )

        cls.test_resourceinstanceid = uuid.uuid4()

        instance, created = models.ResourceInstance.objects.get_or_create(
            graph_id=cls.search_model_graphid,
            resourceinstanceid=cls.test_resourceinstanceid,
        )
        instance.graph.is_active = True
        instance.graph.save()
        tile_data = {}
        tile_data[cls.search_model_name_nodeid] = {
            "en": {"value": "Etiwanda Avenue Street Trees", "direction": "ltr"}
        }
        new_tile = Tile(
            resourceinstance_id=cls.test_resourceinstanceid,
            data=tile_data,
            nodegroup_id=cls.search_model_name_nodeid,
        )
        new_tile.save()
        skos = SKOSReader()
        rdf = skos.read_file("tests/fixtures/data/concept_label_test_scheme.xml")
        ret = skos.save_concepts_from_skos(rdf)

        skos = SKOSReader()
        rdf = skos.read_file("tests/fixtures/data/concept_label_test_collection.xml")
        ret = skos.save_concepts_from_skos(rdf)
        cls.valueid = "dadaeee5-57ef-409d-a6cf-98d332fdada8"
        cultural_period_tile = Tile(
            data={cls.search_model_cultural_period_nodeid: cls.valueid},
            nodegroup_id=cls.search_model_cultural_period_nodeid,
            resourceinstance_id=cls.test_resourceinstanceid,
        )
        cultural_period_tile.save(index=False)
        cultural_period_tile.index()
        # TODO: create geospatial test data

        # Without some sleep, the next class's setup might fail when
        # get_resource_model_label() raises Node.DoesNotExist
        time.sleep(1)

    @classmethod
    def tearDownClass(cls):
        export_dir = "tests/fixtures/data/export_deliverables/"
        for zip_file in glob.glob(os.path.join(export_dir, "*.zip")):
            try:
                os.remove(zip_file)
            except OSError:
                pass

        se = SearchEngineFactory().create()
        q = Query(se=se)
        for indexname in [TERMS_INDEX, CONCEPTS_INDEX, RESOURCES_INDEX]:
            q.delete(index=indexname, refresh=True)
        super().tearDownClass()

    def test_search_export_no_request(self):
        """Test SearchResultsExporter without search request"""
        with self.assertRaisesMessage(Exception, "Need to pass in a search request"):
            SearchResultsExporter()

    def test_invalid_format(self):
        """Test SearchResultsExporter with invalid format for shapefile export"""
        request = self.factory.get(
            "/search?tiles=true&export=true&format=shp&compact=false"
        )
        request.user = self.user
        with self.assertRaisesMessage(
            Exception, "Results must be compact to export to shapefile"
        ):
            SearchResultsExporter(search_request=request)

    def test_export_to_csv(self):
        request = self.factory.get("/search?tiles=True&export=True&format=tilecsv")
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        result, _ = exporter.export(format="tilecsv", report_link="false")
        self.assertIn(".csv", result[0]["name"])

    def test_write_export_to_zip(self):
        request = self.factory.get("/search?tiles=True&export=True&format=tilecsv")
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        result, info = exporter.export(format="tilecsv", report_link="false")
        path = Path(settings.MEDIA_ROOT) / "export_deliverables" / "test.zip"
        self.addCleanup(os.remove, path)
        uuid = exporter.write_export_zipfile(result, info, "test")
        self.assertIsNotNone(uuid)

    # def test_export_to_shp(self):
    #     """Test exporting search results to SHP format"""
    #     request = self.factory.get('/search?tiles=True&export=True&format=shp&compact=True')
    #     request.user = self.user
    #     exporter = SearchResultsExporter(search_request=request)
    #     result = exporter.export(format='shp', report_link='false')
    #     self.assertTrue(any('.shp' in file['name'] for file in result))

    # def test_export_to_geojson(self):
    #     """Test exporting search results to GeoJSON format"""
    #     request = self.factory.get('/search?tiles=True&export=True&format=geojson')
    #     request.user = self.user
    #     exporter = SearchResultsExporter(search_request=request)
    #     result, _ = exporter.export(format='geojson', report_link='false')
    #     self.assertEqual(result['type'], 'FeatureCollection')

    # def test_link_append(self):
    #     """Test appending report link to export"""
    #     request = self.factory.get('/search?tiles=True&export=True&format=tilecsv&reportlink=true')
    #     request.user = self.user
    #     exporter = SearchResultsExporter(search_request=request)
    #     result, _ = exporter.export(format='tilecsv', report_link='true')
    #     self.assertIn('Link', result[0]['outputfile'].getvalue())

    def test_export_to_csv_with_system_values(self):
        """Test exporting search results to CSV with system values included"""
        request = self.factory.get(
            "/search?tiles=True&export=True&format=tilecsv&exportsystemvalues=true"
        )
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        result, _ = exporter.export(format="tilecsv", report_link="false")
        self.assertIn(".csv", result[0]["name"])
        csv_content = result[0]["outputfile"].getvalue()
        csv_reader = csv.DictReader(io.StringIO(csv_content))
        cultural_period_column_name = self.search_model_cultural_period_nodename
        for row in csv_reader:
            self.assertTrue(len(row) > 1, f"{len(row)} column(s) in csv row: {row}")
            cultural_period_value = row[cultural_period_column_name]
            self.assertTrue(
                is_valid_uuid(cultural_period_value),
                f"Expected UUID, got {cultural_period_value}",
            )
            break

    def test_export_to_csv_without_system_values(self):
        """Test exporting search results to CSV without system values"""
        request = self.factory.get(
            "/search?tiles=True&export=True&format=tilecsv&exportsystemvalues=false"
        )
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        result, _ = exporter.export(format="tilecsv", report_link="false")
        self.assertIn(".csv", result[0]["name"])
        csv_content = result[0]["outputfile"].getvalue()
        csv_reader = csv.DictReader(io.StringIO(csv_content))
        cultural_period_column_name = self.search_model_cultural_period_nodename
        for row in csv_reader:
            self.assertTrue(len(row) > 1, f"{len(row)} columns in csv row: {row}")
            cultural_period_value = row[cultural_period_column_name]
            self.assertFalse(
                is_valid_uuid(cultural_period_value),
                f"Expected non-UUID, got {cultural_period_value}",
            )
            break

    def test_export_respects_no_access_to_nodegroup(self):
        """Regression test: search export must not include tile data from a
        nodegroup the requesting user's group has been denied access to. The
        filtering happens upstream, in search_results.py's post_search_hook,
        via the same get_nodegroups_by_perm mechanism affected by #12842.
        """
        cultural_period_column_name = self.search_model_cultural_period_nodename

        def get_first_row_value():
            request = self.factory.get("/search?tiles=True&export=True&format=tilecsv")
            request.user = self.user
            exporter = SearchResultsExporter(search_request=request)
            result, _ = exporter.export(format="tilecsv", report_link="false")
            csv_content = result[0]["outputfile"].getvalue()
            csv_reader = csv.DictReader(io.StringIO(csv_content))
            return next(csv_reader)[cultural_period_column_name]

        self.assertTrue(
            get_first_row_value(),
            "Expected a non-empty value before any restriction is applied",
        )

        group = Group.objects.create(name="test group - export no access")
        self.user.groups.add(group)
        cultural_period_nodegroup = models.NodeGroup.objects.get(
            pk=self.search_model_cultural_period_nodeid
        )
        assign_perm("no_access_to_nodegroup", group, cultural_period_nodegroup)

        # simulate a report/resource-editor page load happening in between --
        # this is exactly what silently corrupted this permission before the
        # #12842 fix, so the test must reconstruct a Graph(dict) here to
        # actually exercise that code path rather than just checking a
        # freshly-assigned permission that was never at risk of corruption
        graph = Graph.objects.get(pk=self.search_model_graphid)
        graph.publish()
        published_graph = models.PublishedGraph.objects.get(
            publication=graph.publication, language="en"
        )
        Graph(published_graph.serialized_graph)

        restricted_value = get_first_row_value()
        self.assertFalse(
            restricted_value,
            f"Expected restricted nodegroup's value to be empty, got {restricted_value!r}",
        )

    def test_login_via_basic_auth_good(self):
        auth_string = "Basic " + b64encode(b"admin:admin").decode("utf-8")
        request = RequestFactory().get(
            reverse("api_export_results"),
            HTTP_AUTHORIZATION=auth_string,
        )
        request.user = User.objects.get(username="anonymous")
        response = SearchExport().get(request)
        self.assertEqual(request.user.username, "admin")
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def _export(self, auth=None, user="anonymous"):
        kwargs = {"HTTP_AUTHORIZATION": auth} if auth else {}
        request = RequestFactory().get(
            reverse("api_export_results"), {"format": "geojson"}, **kwargs
        )
        request.user = User.objects.get(username=user)
        return SearchExport().get(request)

    @staticmethod
    def _basic(creds):
        return "Basic " + b64encode(creds).decode("utf-8")

    def _anonymous_client_export(self, in_exporter_group):
        # Migration 8010 enrolls every pre-existing user, including anonymous.
        group = Group.objects.get(name="Resource Exporter")
        anonymous = User.objects.get(username="anonymous")
        if in_exporter_group:
            anonymous.groups.add(group)
        else:
            anonymous.groups.remove(group)
        return self.client.get(reverse("api_export_results"), {"format": "geojson"})

    def test_export_anonymous_forbidden(self):
        response = self._anonymous_client_export(in_exporter_group=False)
        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)

    def test_export_anonymous_in_exporter_group_allowed(self):
        response = self._anonymous_client_export(in_exporter_group=True)
        self.assertNotIn(
            response.status_code, (HTTPStatus.FORBIDDEN, HTTPStatus.UNAUTHORIZED)
        )

    def test_export_non_exporter_forbidden(self):
        response = self._export(self._basic(b"unprivileged_user:test"))
        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)

    def test_export_exporter_allowed(self):
        user = User.objects.get(username="unprivileged_user")
        user.groups.add(Group.objects.get(name="Resource Exporter"))
        response = self._export(self._basic(b"unprivileged_user:test"))
        self.assertNotIn(
            response.status_code, (HTTPStatus.FORBIDDEN, HTTPStatus.UNAUTHORIZED)
        )

    def test_export_password_with_colon(self):
        user = User.objects.get(username="unprivileged_user")
        user.set_password("pa:ss:word")
        user.save()
        user.groups.add(Group.objects.get(name="Resource Exporter"))
        response = self._export(self._basic(b"unprivileged_user:pa:ss:word"))
        self.assertNotIn(
            response.status_code, (HTTPStatus.FORBIDDEN, HTTPStatus.UNAUTHORIZED)
        )

    def test_export_malformed_auth_header(self):
        for header in (
            "Basic",
            "Basic !!!notbase64",
            "Basic " + b64encode(b"nocolon").decode(),
            "Basic " + b64encode(b"\xff\xfe:x").decode(),
        ):
            with self.subTest(header=header):
                self.assertEqual(
                    self._export(header).status_code, HTTPStatus.UNAUTHORIZED
                )

    def test_export_basic_auth_rate_limited(self):
        cache.clear()
        self.addCleanup(cache.clear)
        bad = self._basic(b"admin:garbage")
        locmem = {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
        with override_settings(CACHES={"default": locmem}):
            limit = int(settings.RATE_LIMIT.split("/")[0])
            statuses = [self._export(bad).status_code for _ in range(limit + 1)]
        self.assertEqual(statuses[:-1], [HTTPStatus.UNAUTHORIZED] * limit)
        self.assertEqual(statuses[-1], HTTPStatus.TOO_MANY_REQUESTS)

    def test_login_via_basic_auth_invalid(self):
        bad_auth_string = "Basic " + b64encode(b"admin:garbage").decode("utf-8")
        request = RequestFactory().get(
            reverse("api_export_results"),
            HTTP_AUTHORIZATION=bad_auth_string,
        )
        request.user = User.objects.get(username="anonymous")
        response = SearchExport().get(request)
        self.assertEqual(request.user.username, "anonymous")
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_script_prefix(self):
        prefix = get_script_prefix()
        set_script_prefix("/nginx")
        self.addCleanup(set_script_prefix, prefix)

        request = self.factory.get("/search?tiles=True&export=True&format=tilecsv")
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        exporter.export(format="tilecsv", report_link="false")

    def test_missing_node_value_tile(self):

        target_tile_data = {
            "81fd5456-9ae8-11f1-96bb-3d59943af363": {
                "en": {"value": "Test Node", "direction": "ltr"}
            }
        }

        link_tile_data = {
            "fda12368-9ae7-11f1-96bb-3d59943af363": "694a67a9-52be-4e59-8c30-7c6855137a9d"
        }

        resource = Resource.objects.create(
            resourceinstanceid="26ad70b1-dc07-4105-80a9-fc0a351e3b7d",
            graph_id="d291a445-fa5f-11e6-afa8-14109fd34195",
        )

        target_tile = Tile.objects.create(
            resourceinstance_id="26ad70b1-dc07-4105-80a9-fc0a351e3b7d",
            data=target_tile_data,
            nodegroup_id="81fd5456-9ae8-11f1-96bb-3d59943af363",
            tileid="694a67a9-52be-4e59-8c30-7c6855137a9d",
        )

        Tile.objects.create(
            resourceinstance_id="26ad70b1-dc07-4105-80a9-fc0a351e3b7d",
            data=link_tile_data,
            nodegroup_id="fda12368-9ae7-11f1-96bb-3d59943af363",
        )

        # synchronous
        resource.index()
        se = SearchEngineFactory().create()
        sync_es(se)

        target_tile.delete()

        request = self.factory.get("/search?tiles=True&export=True&format=tilecsv")
        request.user = self.user
        exporter = SearchResultsExporter(search_request=request)
        files, _ = exporter.export(format="tilecsv", report_link="false")

        csv_content = files[0]["outputfile"].getvalue()
        csv_reader = list(csv.DictReader(io.StringIO(csv_content)))

        exported_value = [
            record["Link Node"]
            for record in csv_reader
            if record["resourceid"] == "26ad70b1-dc07-4105-80a9-fc0a351e3b7d"
        ]
        self.assertEqual(exported_value[0], "Linked Tile Not Found")


def is_valid_uuid(value, version=4):
    """Check if value is a valid UUID."""
    try:
        uuid_obj = uuid.UUID(value, version=version)
        return str(uuid_obj) == value
    except ValueError:
        return False
