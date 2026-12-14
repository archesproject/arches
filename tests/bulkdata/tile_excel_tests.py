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

import json
import os
import uuid
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.db import connection

from arches.app.models.models import TileModel
from arches.app.utils.betterJSONSerializer import JSONDeserializer
from arches.app.utils.data_management.resource_graphs.importer import (
    import_graph as ResourceGraphImporter,
)
from arches.app.utils.i18n import LanguageSynchronizer
from django.contrib.auth.models import User

from arches.app.etl_modules.tile_excel_exporter import TileExcelExporter
from arches.app.etl_modules.tile_excel_importer import TileExcelImporter

from arches.app.etl_modules.base_import_module import FileValidationError

from arches.app.models.models import EditLog, ETLModule, LoadEvent

from tests.base_test import ArchesTransactionTestCase
from tests.bulkdata import branch_excel_tests

# these tests can be run from the command line via
# python manage.py test tests.bulkdata.tile_excel_tests --settings="tests.test_settings"


class TileExcelTests(ArchesTransactionTestCase):
    serialized_rollback = True

    def setUp(self):
        LanguageSynchronizer.synchronize_settings_with_db()
        with open(
            Path(
                settings.TEST_ROOT,
                "fixtures",
                "resource_graphs",
                "Resource Test Model.json",
            ),
            "r",
        ) as f:
            archesfile = JSONDeserializer().deserialize(f)
        ResourceGraphImporter(archesfile["graph"])

    def test_import_tile_excel(self):
        tile_excel_importer = TileExcelImporter()
        load_event = LoadEvent.objects.create(
            user=User.objects.get(username="admin"),
            etl_module=ETLModule.objects.get(pk="b96b8078-23b7-484f-b9d0-8ca304a5f7b6"),
            status="running",
        )

        load_event.save()
        temp = tile_excel_importer.delete_from_default_storage
        tile_excel_importer.delete_from_default_storage = lambda *args: None
        with self.assertRaises(FileValidationError):
            tile_excel_importer.run_load_task(
                None, None, None, None, None, load_event.pk
            )
        tile_excel_importer.delete_from_default_storage = temp

    def test_cli(self):
        out = StringIO()
        excel_file_path = str(
            Path("tests", "fixtures", "data", "uploadedfiles", "tile_excel_test.xlsx")
        )
        call_command("etl", "tile-excel-importer", source=excel_file_path, stdout=out)
        self.assertIn("succeeded", out.getvalue())

        new_tiles = TileModel.objects.all()
        self.assertEqual(new_tiles.count(), 6)
        self.assertEqual(new_tiles.filter(sortorder=1).count(), 2)

    def test_cli_no_index(self):
        out = StringIO()
        excel_file_path = str(
            Path("tests", "fixtures", "data", "uploadedfiles", "tile_excel_test.xlsx")
        )
        with patch(
            "arches.app.etl_modules.save.index_resources_by_transaction"
        ) as mock_index:
            call_command(
                "etl",
                "tile-excel-importer",
                source=excel_file_path,
                index=False,
                stdout=out,
            )
            mock_index.assert_not_called()

        self.assertIn("succeeded", out.getvalue())
        self.assertEqual(TileModel.objects.all().count(), 6)

        load_event = LoadEvent.objects.filter(status="completed").last()
        self.assertIsNotNone(load_event)

    def test_cli_calls_post_import_with_load_id(self):
        excel_file_path = str(
            Path("tests", "fixtures", "data", "uploadedfiles", "tile_excel_test.xlsx")
        )
        with patch(
            "arches.app.etl_modules.save._call_post_import_functions"
        ) as mock_post_import:
            call_command(
                "etl",
                "tile-excel-importer",
                source=excel_file_path,
                index=False,
                stdout=StringIO(),
            )

        mock_post_import.assert_called_once()
        (loadid,) = mock_post_import.call_args.args
        self.assertTrue(EditLog.objects.filter(transactionid=loadid).exists())

    def test_export_with_orphaned_tile_node(self):
        """Export should not raise KeyError when tile tiledata contains a node
        UUID that is not in the graph (simulating a deleted node)."""
        excel_file_path = str(
            Path("tests", "fixtures", "data", "uploadedfiles", "tile_excel_test.xlsx")
        )
        call_command("etl", "tile-excel-importer", source=excel_file_path)

        fake_node_id = "00000000-0000-0000-0000-000000000000"
        name_nodegroup_id = "c9b37b7c-17b3-11eb-a708-acde48001122"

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
                [json.dumps({fake_node_id: "orphaned value"}), name_nodegroup_id],
            )
            self.assertEqual(
                cursor.rowcount,
                1,
                "Expected at least one tile in the name nodegroup from importer",
            )

        load_id = "5d288e76-ebd3-11ee-85b8-0242ac120005"
        graph_id = "c9b37a14-17b3-11eb-a708-acde48001122"
        graph_name = "Resource Test Model"
        file_name = "tile_exporter_orphaned_node_test"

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

        exporter = TileExcelExporter(loadid=load_id)
        exporter.run_export_task(
            load_id=load_id,
            graph_id=graph_id,
            graph_name=graph_name,
            resource_ids=None,
            filename=file_name,
        )

        self.assertTrue(os.path.exists(exported_file_path))


class TileExcelExportValueTests(branch_excel_tests.BranchExcelExportValueTests):
    exporter_class = TileExcelExporter
    default_export_concepts_as = "labels"

    def export_cell(self, node_value, export_concepts_as):
        nodegroup_id = str(self.node.nodegroup_id)
        tile = {
            "tileid": uuid.uuid4(),
            "tiledata": json.dumps({str(self.node.pk): node_value}),
            "nodegroupid": nodegroup_id,
            "resourceinstanceid": uuid.uuid4(),
        }
        exporter = TileExcelExporter(loadid=uuid.uuid4())
        module = "arches.app.etl_modules.tile_excel_exporter"
        with (
            patch(
                f"{module}.get_card_names_by_nodegroup",
                return_value={nodegroup_id: "card"},
            ),
            patch.object(
                exporter,
                "get_tiles_by_resource",
                return_value=[(tile["resourceinstanceid"], [tile])],
            ),
            patch(f"{module}.create_tile_excel_workbook") as create_workbook,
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
        return tiles_to_export["card"][0][self.node.alias]
