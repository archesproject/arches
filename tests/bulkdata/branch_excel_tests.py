"""
ARCHES - a program developed to inventory and manage immovable cultural heritage.
Copyright (C) 2013 J. Paul Getty Trust and World Monuments Fund

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.
"""

from io import StringIO
import json
import shutil
import os
import uuid
from types import SimpleNamespace
from unittest.mock import patch
from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models.models import (
    Concept,
    DDataType,
    EditLog,
    ETLModule,
    Node,
    Value,
)
from arches.app.models.graph import Graph
from arches.app.utils.betterJSONSerializer import JSONDeserializer
from arches.app.utils.data_management.resource_graphs.importer import (
    import_graph as resource_graph_importer,
)
from arches.app.utils.i18n import LanguageSynchronizer
from arches.app.etl_modules.branch_excel_importer import BranchExcelImporter
from arches.app.etl_modules.branch_excel_exporter import (
    BranchExcelExporter,
    tile_tree_query,
)
from arches.app.models.system_settings import settings
from arches.extensions.controlled_lists.datatypes.datatypes import ReferenceDataType
from tests.base_test import ArchesTransactionTestCase
from tests.extensions.controlled_lists import test_views as controlled_list_tests
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.db import connection
from django.http import HttpRequest
from django.test import RequestFactory, TestCase

# these tests can be run from the command line via
# python manage.py test tests.bulkdata.branch_excel_tests --settings="tests.test_settings"


class BranchExcelTests(ArchesTransactionTestCase):
    serialized_rollback = True

    def setUp(self):
        LanguageSynchronizer.synchronize_settings_with_db()
        with open(
            os.path.join("tests/fixtures/resource_graphs/branch_excel_test.json"), "r"
        ) as f:
            archesfile = JSONDeserializer().deserialize(f)
        resource_graph_importer(archesfile["graph"])
        graph = Graph.objects.get(graphid="a5c3946a-a9c0-4472-9191-ffc0f35a5901")
        graph.publish(user=self.test_users["admin"])

        request = HttpRequest()
        request.method = "POST"
        request.user = self.test_users["admin"]
        load_id = "d481d116-7c1e-4b36-b7ef-85963d482db0"
        xls_file = "branch_excel_test.xlsx"
        details = {
            "result": {
                "summary": {
                    "name": "branch_excel_test.xlsx",
                    "size": "6.61 kb",
                    "cumulative_files_size": 6773,
                    "files": {"branch_excel_test.xlsx": {"size": "6.61 kb"}},
                }
            }
        }

        with connection.cursor() as cursor:
            cursor.execute(
                """INSERT INTO load_event (loadid, complete, etl_module_id, user_id) values (%s, FALSE, '0a0cea7e-b59a-431a-93d8-e9f8c41bdd6b', 1)""",
                [
                    load_id,
                ],
            )

        request.POST.__setitem__("load_id", load_id)
        request.POST.__setitem__("load_details", json.dumps(details))

        tmp_path = default_storage.path(
            os.path.join(settings.UPLOADED_FILES_DIR, "tmp", load_id)
        )
        xls_file = default_storage.path(
            os.path.join(settings.UPLOADED_FILES_DIR, xls_file)
        )

        if not os.path.exists(tmp_path):
            os.makedirs(tmp_path)

        shutil.copy(xls_file, tmp_path)
        importer = BranchExcelImporter(request=request, loadid=load_id)
        importer.write(request)

    def tearDown(self):
        file_name = "branch_exporter_test"
        exported_file_path = os.path.join(
            "tests/fixtures/data/archestemp", file_name + "." + "zip"
        )
        if os.path.exists(exported_file_path):
            os.remove(exported_file_path)

        uploaded_files_dir = default_storage.path(settings.UPLOADED_FILES_DIR)
        for file_name in os.listdir(uploaded_files_dir):
            if file_name.startswith("tile_excel_test_") and file_name.endswith(".xlsx"):
                os.remove(os.path.join(uploaded_files_dir, file_name))

    def test_write(self):
        load_id = "d481d116-7c1e-4b36-b7ef-85963d482db0"
        edits = EditLog.objects.filter(transactionid=load_id)
        self.assertTrue(len(edits) == 11)

    def test_export(self):
        load_id = "2d288e76-ebd3-11ee-85b8-0242ac120005"
        graph_id = "a5c3946a-a9c0-4472-9191-ffc0f35a5901"
        graph_name = "branch_excel_test"
        resource_ids = None
        file_name = "branch_exporter_test"
        kwargs = {"filename": file_name}

        exporter = BranchExcelExporter(loadid=load_id)
        exporter.run_export_task(
            load_id=load_id,
            graph_id=graph_id,
            graph_name=graph_name,
            resource_ids=resource_ids,
            **kwargs,
        )
        exported_file_path = os.path.join(
            "tests/fixtures/data/archestemp", file_name + "." + "zip"
        )
        exported = os.path.exists(exported_file_path)

        self.assertTrue(exported)

    def test_export_with_missing_tile_node(self):
        """Export should not raise KeyError when a tile's tiledata is missing a node
        that exists in the graph (simulating a node added after tiles were created)."""
        string_nodeid = "1dd75892-4f62-11ef-be0d-323af0a1fd6a"
        string_nodegroup_id = "1dd75892-4f62-11ef-be0d-323af0a1fd6a"

        # Remove the node UUID from a tile's tiledata, simulating a tile
        # that was created before the node was added to the graph.
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE tiles
                SET tiledata = tiledata - %s
                WHERE tileid = (
                    SELECT tileid FROM tiles WHERE nodegroupid = %s LIMIT 1
                )
                """,
                [string_nodeid, string_nodegroup_id],
            )
            self.assertEqual(
                cursor.rowcount,
                1,
                "Expected at least one tile in the string nodegroup from setUp import",
            )

        load_id = "3d288e76-ebd3-11ee-85b8-0242ac120005"
        graph_id = "a5c3946a-a9c0-4472-9191-ffc0f35a5901"
        graph_name = "branch_excel_test"
        file_name = "branch_exporter_missing_node_test"

        exported_file_path = os.path.join(
            "tests/fixtures/data/archestemp", file_name + ".zip"
        )
        self.addCleanup(
            lambda: (
                os.remove(exported_file_path)
                if os.path.exists(exported_file_path)
                else None
            )
        )

        exporter = BranchExcelExporter(loadid=load_id)
        exporter.run_export_task(
            load_id=load_id,
            graph_id=graph_id,
            graph_name=graph_name,
            resource_ids=None,
            filename=file_name,
        )

        self.assertTrue(os.path.exists(exported_file_path))

    def test_export_with_orphaned_tile_node(self):
        """Export should not raise KeyError when tile tiledata contains a node
        UUID that is not in the graph (simulating a deleted node)."""
        fake_node_id = "00000000-0000-0000-0000-000000000000"
        string_nodegroup_id = "1dd75892-4f62-11ef-be0d-323af0a1fd6a"

        # Add a fake node UUID to a tile's tiledata, simulating an orphaned
        # node reference after the node was deleted from the graph.
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE tiles
                SET tiledata = tiledata || %s::jsonb
                WHERE tileid = (
                    SELECT tileid FROM tiles WHERE nodegroupid = %s LIMIT 1
                )
                """,
                [json.dumps({fake_node_id: "orphaned value"}), string_nodegroup_id],
            )
            self.assertEqual(
                cursor.rowcount,
                1,
                "Expected at least one tile in the string nodegroup from setUp import",
            )

        load_id = "4d288e76-ebd3-11ee-85b8-0242ac120005"
        graph_id = "a5c3946a-a9c0-4472-9191-ffc0f35a5901"
        graph_name = "branch_excel_test"
        file_name = "branch_exporter_orphaned_node_test"

        exported_file_path = os.path.join(
            "tests/fixtures/data/archestemp", file_name + ".zip"
        )
        self.addCleanup(
            lambda: (
                os.remove(exported_file_path)
                if os.path.exists(exported_file_path)
                else None
            )
        )

        exporter = BranchExcelExporter(loadid=load_id)
        exporter.run_export_task(
            load_id=load_id,
            graph_id=graph_id,
            graph_name=graph_name,
            resource_ids=None,
            filename=file_name,
        )

        self.assertTrue(os.path.exists(exported_file_path))

    def test_get_tiles_by_resource_across_batches(self):
        """Tiles should be grouped under the right resource, in input order, with
        parents before children and an empty list for a resource with no tiles,
        regardless of batch size."""
        graph_id = "a5c3946a-a9c0-4472-9191-ffc0f35a5901"
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT t.resourceinstanceid::text, array_agg(t.tileid::text)
                FROM tiles t
                JOIN resource_instances r ON r.resourceinstanceid = t.resourceinstanceid
                WHERE r.graphid = %s
                GROUP BY t.resourceinstanceid
                """,
                [graph_id],
            )
            tileids_by_resource = {
                resource_id: sorted(tileids)
                for resource_id, tileids in cursor.fetchall()
            }
            self.assertGreaterEqual(
                len(tileids_by_resource),
                2,
                "Expected at least two resources with tiles from setUp import",
            )

            # Nest one tile under another so the tile tree has depth.
            parent_tileid, child_tileid = next(
                tileids for tileids in tileids_by_resource.values() if len(tileids) >= 2
            )[:2]
            cursor.execute(
                """UPDATE tiles SET parenttileid = %s WHERE tileid = %s""",
                [parent_tileid, child_tileid],
            )

            resource_ids = sorted(tileids_by_resource)
            resource_ids.insert(1, str(uuid.uuid4()))  # a resource with no tiles

            exporter = BranchExcelExporter()
            for batch_size in (1, 2, 500):
                with self.subTest(batch_size=batch_size):
                    exporter.resource_batch_size = batch_size
                    results = list(
                        exporter.get_tiles_by_resource(
                            cursor, tile_tree_query, resource_ids
                        )
                    )
                    self.assertEqual(
                        [resource_id for resource_id, _ in results], resource_ids
                    )
                    for resource_id, tiles in results:
                        self.assertEqual(
                            sorted(str(tile["tileid"]) for tile in tiles),
                            tileids_by_resource.get(resource_id, []),
                        )
                        seen_tileids = set()
                        for tile in tiles:
                            self.assertEqual(
                                str(tile["resourceinstanceid"]), resource_id
                            )
                            if tile["parenttileid"] is not None:
                                self.assertIn(str(tile["parenttileid"]), seen_tileids)
                            seen_tileids.add(str(tile["tileid"]))
                            if str(tile["tileid"]) == child_tileid:
                                self.assertEqual(tile["depth"], 1)

    def test_cli(self):
        out = StringIO()
        excel_file_path = "tests/fixtures/data/uploadedfiles/branch_excel_test.xlsx"
        call_command("etl", "branch-excel-importer", source=excel_file_path, stdout=out)

        self.assertIn("succeeded", out.getvalue())


class CustomReferenceDataType(ReferenceDataType):
    pass


class BranchExcelExportValueTests(TestCase):
    exporter_class = BranchExcelExporter

    @classmethod
    def setUpTestData(cls):
        list_tests = controlled_list_tests.ListTests
        list_tests.setUpTestData()
        cls.node = Node.objects.get(pk=list_tests.node_using_list1.pk)
        cls.item = list_tests.list1.list_items.get(sortorder=0)
        cls.reference_value = [cls.item.build_tile_value()]
        cls.wood = cls.create_concept_value("Wood")
        cls.stone = cls.create_concept_value("Stone")
        cls.option_a, cls.option_b = str(uuid.uuid4()), str(uuid.uuid4())
        cls.domain_config = {
            "options": [
                {"id": cls.option_a, "selected": False, "text": {"en": "Option A"}},
                {"id": cls.option_b, "selected": False, "text": {"en": "Option B"}},
            ]
        }

    @staticmethod
    def create_concept_value(label):
        value = Value.objects.create(
            concept=Concept.objects.create(nodetype_id="Concept", legacyoid=label),
            valuetype_id="prefLabel",
            value=label,
            language_id="en",
        )
        return str(value.pk)

    def use_datatype(self, datatype, config=None):
        Node.objects.filter(pk=self.node.pk).update(
            datatype=datatype, config=config or {}
        )

    def export_cell(self, node_value, export_concepts_as):
        nodegroup_id = str(self.node.nodegroup_id)
        tile = {
            "tileid": uuid.uuid4(),
            "parenttileid": None,
            "tiledata": json.dumps({str(self.node.pk): node_value}),
            "nodegroupid": nodegroup_id,
            "resourceinstanceid": uuid.uuid4(),
            "depth": 0,
        }
        nodegroup_tree = [
            {"nodegroupid": nodegroup_id, "root_nodegroup": nodegroup_id, "alias": "ng"}
        ]
        exporter = BranchExcelExporter(loadid=uuid.uuid4())
        module = "arches.app.etl_modules.branch_excel_exporter"
        with (
            patch(f"{module}.dictfetchall", return_value=nodegroup_tree),
            patch.object(
                exporter,
                "get_tiles_by_resource",
                return_value=[(tile["resourceinstanceid"], [tile])],
            ),
            patch(f"{module}.create_workbook") as create_workbook,
            patch.object(
                exporter,
                "get_files_in_zip_file",
                return_value=(
                    SimpleNamespace(
                        fileid=uuid.uuid4(), path=SimpleNamespace(name="export.zip")
                    ),
                    [],
                    [],
                    [],
                ),
            ),
        ):
            exporter.run_export_task(
                uuid.uuid4(),
                self.node.graph_id,
                "graph",
                [tile["resourceinstanceid"]],
                export_concepts_as=export_concepts_as,
            )
        tiles_to_export = create_workbook.call_args.args[1]
        return tiles_to_export["ng"][0][self.node.alias]

    def test_reference_export_value_types(self):
        value = self.reference_value
        self.assertEqual(self.export_cell(value, "uuids"), str(self.item.pk))
        self.assertEqual(self.export_cell(value, "uris"), self.item.uri)
        self.assertEqual(self.export_cell(value, "labels"), "label0-pref")

    def test_concept_export_value_types(self):
        self.use_datatype("concept")
        self.assertEqual(self.export_cell(self.wood, "uuids"), self.wood)
        # Concepts have no uris, so they fall back to ids
        self.assertEqual(self.export_cell(self.wood, "uris"), self.wood)
        self.assertEqual(self.export_cell(self.wood, "labels"), "Wood")

    def test_concept_list_export_value_types(self):
        self.use_datatype("concept-list")
        value = [self.wood, self.stone]
        ids = f"{self.wood},{self.stone}"
        self.assertEqual(self.export_cell(value, "uuids"), ids)
        self.assertEqual(self.export_cell(value, "uris"), ids)
        self.assertEqual(self.export_cell(value, "labels"), "Wood,Stone")

    def test_domain_value_export_value_types(self):
        self.use_datatype("domain-value", self.domain_config)
        self.assertEqual(self.export_cell(self.option_a, "uuids"), self.option_a)
        # Domain options have no uris, so they fall back to ids
        self.assertEqual(self.export_cell(self.option_a, "uris"), self.option_a)
        self.assertEqual(self.export_cell(self.option_a, "labels"), "Option A")

    def test_domain_value_list_export_value_types(self):
        self.use_datatype("domain-value-list", self.domain_config)
        value = [self.option_a, self.option_b]
        ids = f"{self.option_a},{self.option_b}"
        self.assertEqual(self.export_cell(value, "uuids"), ids)
        self.assertEqual(self.export_cell(value, "uris"), ids)
        self.assertEqual(self.export_cell(value, "labels"), "Option A,Option B")

    def test_domain_label_export_with_missing_option(self):
        """An option removed from the node exports as its id."""
        missing = str(uuid.uuid4())
        logger_name = "arches.app.datatypes.datatypes"
        self.use_datatype("domain-value", self.domain_config)
        with self.assertLogs(logger_name, level="WARNING"):
            self.assertEqual(self.export_cell(missing, "labels"), missing)
        self.use_datatype("domain-value-list", self.domain_config)
        with self.assertLogs(logger_name, level="WARNING"):
            self.assertEqual(
                self.export_cell([self.option_a, missing], "labels"),
                f"Option A,{missing}",
            )

    def test_labels_with_commas_survive_reimport(self):
        datatype_factory = DataTypeFactory()

        paint = self.create_concept_value("Paint, oil")
        self.use_datatype("concept-list")
        exported = self.export_cell([paint, self.wood], "labels")
        self.assertEqual(exported, '"Paint, oil",Wood')
        concept_list = datatype_factory.get_instance("concept-list")
        label_ids = {"Paint, oil": paint, "Wood": self.wood}
        with patch.object(
            concept_list,
            "lookup_labelid_from_label",
            side_effect=lambda label, config: label_ids[label],
        ):
            self.assertEqual(
                concept_list.transform_value_for_tile(exported), [paint, self.wood]
            )

        self.domain_config["options"][0]["text"]["en"] = "Option A, revised"
        self.use_datatype("domain-value-list", self.domain_config)
        value = [self.option_a, self.option_b]
        exported = self.export_cell(value, "labels")
        self.assertEqual(exported, '"Option A, revised",Option B')
        domain_list = datatype_factory.get_instance("domain-value-list")
        with patch.object(domain_list, "value_lookup", {}):
            self.assertEqual(
                domain_list.transform_value_for_tile(
                    exported, nodeid=str(self.node.pk)
                ),
                value,
            )

    def test_custom_reference_datatype_export_value_types(self):
        custom_reference = CustomReferenceDataType(
            DDataType.objects.get(pk="reference")
        )
        get_instance = DataTypeFactory.get_instance

        def get_custom_instance(factory, datatype):
            if datatype == "custom-reference":
                return custom_reference
            return get_instance(factory, datatype)

        node_lookup = {
            str(self.node.pk): {
                "alias": self.node.alias,
                "datatype": "custom-reference",
                "config": self.node.config,
            }
        }
        with (
            patch.object(
                DataTypeFactory,
                "get_instance",
                autospec=True,
                side_effect=get_custom_instance,
            ),
            patch.object(
                self.exporter_class, "get_node_lookup_by_id", return_value=node_lookup
            ),
        ):
            value = self.reference_value
            self.assertEqual(self.export_cell(value, "uuids"), str(self.item.pk))
            self.assertEqual(self.export_cell(value, "uris"), self.item.uri)
            self.assertEqual(self.export_cell(value, "labels"), "label0-pref")

    def test_missing_export_concepts_as_uses_uuids(self):
        self.assertEqual(
            self.export_cell(self.reference_value, None),
            self.export_cell(self.reference_value, "uuids"),
        )
        self.use_datatype("concept-list")
        value = [self.wood, self.stone]
        self.assertEqual(
            self.export_cell(value, None), self.export_cell(value, "uuids")
        )

    def test_request_options_reach_export_task(self):
        """The choices in the request survive the trip through the celery task."""
        etl_module = ETLModule.objects.get(classname=self.exporter_class.__name__)
        load_id = str(uuid.uuid4())
        request = RequestFactory().post(
            "/etl-manager",
            {
                "module": str(etl_module.pk),
                "load_id": load_id,
                "graph_id": str(self.node.graph_id),
                "graph_name": "graph",
                "export_concepts_as": "uris",
                "filename": "my-export",
            },
        )
        request.user = User.objects.get(username="admin")

        def run_task_now(task, args=(), kwargs=None, **options):
            task(*args, **(kwargs or {}))
            return SimpleNamespace(task_id=str(uuid.uuid4()))

        with (
            patch(
                "arches.app.utils.task_management.check_if_celery_available",
                return_value=True,
            ),
            patch(
                "celery.app.task.Task.apply_async",
                autospec=True,
                side_effect=run_task_now,
            ),
            patch("arches.app.tasks.notify_completion"),
            patch.object(self.exporter_class, "run_export_task") as run_export_task,
        ):
            self.exporter_class(request=request, loadid=load_id).export(request)

        run_export_task.assert_called_once()
        options = run_export_task.call_args.kwargs
        self.assertEqual(options["export_concepts_as"], "uris")
        self.assertEqual(options["filename"], "my-export")

    def test_get_export_value_type(self):
        datatype_factory = DataTypeFactory()
        cases = [
            ("reference", "uris", "uri"),
            ("concept", "uris", "id"),
            ("domain-value-list", "uris", "id"),
            ("reference", "uuids", "id"),
            ("concept", "uuids", "id"),
            ("reference", "labels", "label"),
            ("concept", None, "label"),
            ("string", "uuids", None),
        ]
        for datatype, export_concepts_as, expected in cases:
            with self.subTest(datatype=datatype, export_concepts_as=export_concepts_as):
                self.assertEqual(
                    datatype_factory.get_instance(datatype).get_export_value_type(
                        export_concepts_as
                    ),
                    expected,
                )
