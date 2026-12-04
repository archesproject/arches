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

import copy
import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User

from arches.app.datatypes.base import BaseDataType
from arches.app.datatypes.datatypes import (
    DataTypeFactory,
    ResourceInstanceListDataType,
)
from arches.app.models.graph import Graph, GraphValidationError
from arches.app.models.models import (
    DDataType,
    GraphModel,
    Language,
    Node,
    ResourceInstance,
    ResourceInstanceLifecycle,
    TileModel,
)
from arches.app.models.tile import Tile
from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.utils.datatypes.datatype_tests --settings="tests.test_settings"


class AllDataTypeTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.factory = DataTypeFactory()
        cls.graph = Graph.objects.create_graph(
            name="AllDataTypeTests graph", is_resource=True
        )
        # Reuse this mock node for all datatypes.
        cls.mock_node = Node.objects.create(
            istopnode=True, graph=cls.graph, datatype="node-value"
        )
        # Add enough config properties to make all datatypes happy.
        cls.mock_node.config = {"falseLabel": "False", "nodeid": str(cls.mock_node.pk)}
        cls.mock_node.save()
        cls.datatypes = DDataType.objects.exclude(pk="semantic").values_list(
            "pk", flat=True
        )

    def test_as_json_handles_none(self):
        mock_tile = TileModel(data={str(self.mock_node.pk): None}, provisionaledits={})
        for datatype in self.datatypes:
            instance = self.factory.get_instance(datatype)
            with self.subTest(datatype=datatype):
                self.assertEqual(
                    instance.to_json(mock_tile, self.mock_node)["@display_value"],
                    "",
                )


class BaseDataTypeTests(ArchesTestCase):
    def test_get_tile_data_only_none(self):
        base = BaseDataType()
        node_id = str(uuid.uuid4())
        resourceinstance_id = str(uuid.uuid4())
        tile_data = {node_id: None}
        tile_holding_only_none = Tile(
            {
                "resourceinstance_id": resourceinstance_id,
                "parenttile_id": "",
                "nodegroup_id": node_id,
                "tileid": "",
                "data": tile_data,
            }
        )

        self.assertEqual(base.get_tile_data(tile_holding_only_none), tile_data)


class BooleanDataTypeTests(ArchesTestCase):
    def test_validate(self):
        boolean = DataTypeFactory().get_instance("boolean")

        for good in ["true", "True", "false", "False", "yes", "no", None]:
            with self.subTest(input=good):
                no_errors = boolean.validate(good)
                self.assertEqual(len(no_errors), 0)

        for bad in ["garbage", "str", "None"]:
            with self.subTest(input=bad):
                errors = boolean.validate(bad)
                self.assertEqual(len(errors), 1)

    def test_tile_transform(self):
        boolean = DataTypeFactory().get_instance("boolean")

        truthy_values = []
        falsy_values = []
        for truthy in truthy_values:
            with self.subTest(input=truthy):
                self.assertTrue(boolean.transform_value_for_tile(truthy))
        for falsy in falsy_values:
            with self.subTest(input=falsy):
                self.assertFalse(boolean.transform_value_for_tile(falsy))

        with self.assertRaises(ValueError):
            boolean.transform_value_for_tile(None)


class StringDataTypeTests(ArchesTestCase):
    def test_string_validate(self):
        string = DataTypeFactory().get_instance("string")
        some_errors = string.validate("")
        self.assertGreater(len(some_errors), 0)
        no_errors = string.validate({"en": {"value": "hello", "direction": "ltr"}})
        self.assertEqual(len(no_errors), 0)

    def test_tile_transform(self):
        string = DataTypeFactory().get_instance("string")
        new_language = Language(
            code="fa", name="Fake", default_direction="ltr", scope="system"
        )
        new_language.save()
        tile_value = string.transform_value_for_tile("hello|fa")
        self.assertEqual(type(tile_value), dict)
        self.assertTrue("fa" in tile_value.keys())
        new_language.delete()

    def test_tile_clean(self):
        string = DataTypeFactory().get_instance("string")
        nodeid = "72048cb3-adbc-11e6-9ccf-14109fd34195"
        resourceinstanceid = "40000000-0000-0000-0000-000000000000"

        json_all_empty_strings = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {nodeid: {"en": {"value": "", "direction": "ltr"}}},
        }
        tile1 = Tile(json_all_empty_strings)
        string.clean(tile1, nodeid)

        self.assertIsNone(tile1.data[nodeid])

        json_some_empty_strings = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {
                nodeid: {
                    "en": {"value": "", "direction": "ltr"},
                    "de": {"value": "danke", "direction": "ltr"},
                }
            },
        }
        tile2 = Tile(json_some_empty_strings)
        string.clean(tile2, nodeid)

        self.assertIsNotNone(tile2.data[nodeid])


class URLDataTypeTests(ArchesTestCase):
    def test_validate(self):
        url = DataTypeFactory().get_instance("url")

        # Valid tile
        no_errors = url.validate(
            {"url": "https://www.google.com/", "url_label": "Google"}
        )
        self.assertEqual(len(no_errors), 0)
        # Invalid URL
        some_errors_invalid_url = url.validate({"url": "google", "url_label": "Google"})
        self.assertEqual(len(some_errors_invalid_url), 1)
        # No URL added - cannot save label without URL
        some_errors_no_url = url.validate({"url_label": "Google"})
        self.assertEqual(len(some_errors_no_url), 1)
        # No URL added - with url empty string in object
        some_errors_no_url = url.validate({"url": "", "url_label": "Google"})
        self.assertEqual(len(some_errors_no_url), 1)

    def test_pre_tile_save(self):
        url = DataTypeFactory().get_instance("url")

        nodeid = "c0ed4b2a-c4cc-11ee-9626-00155de1df34"
        resourceinstanceid = "40000000-0000-0000-0000-000000000000"

        url_no_label = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {nodeid: {"url": "https://www.google.com/"}},
        }
        tile1 = Tile(url_no_label)
        url.pre_tile_save(tile1, nodeid)
        self.assertIsNotNone(tile1.data[nodeid])
        self.assertTrue("url_label" in tile1.data[nodeid])
        self.assertFalse(tile1.data[nodeid]["url_label"])

        url_with_label = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {nodeid: {"url": "https://www.google.com/", "url_label": "Google"}},
        }
        tile2 = Tile(url_with_label)
        url.pre_tile_save(tile2, nodeid)
        self.assertIsNotNone(tile2.data[nodeid])
        self.assertTrue("url_label" in tile2.data[nodeid])
        self.assertTrue(tile2.data[nodeid]["url_label"])

    def test_clean(self):
        url = DataTypeFactory().get_instance("url")

        nodeid = "c0ed4b2a-c4cc-11ee-9626-00155de1df34"
        resourceinstanceid = "40000000-0000-0000-0000-000000000000"

        empty_data = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {nodeid: {"url": "", "url_label": ""}},
        }
        tile1 = Tile(empty_data)
        url.clean(tile1, nodeid)
        self.assertIsNone(tile1.data[nodeid])

    def test_pre_structure_tile_data(self):
        url = DataTypeFactory().get_instance("url")

        nodeid = "c0ed4b2a-c4cc-11ee-9626-00155de1df34"
        resourceinstanceid = "40000000-0000-0000-0000-000000000000"

        data_without_label = {
            "resourceinstance_id": resourceinstanceid,
            "parenttile_id": "",
            "nodegroup_id": nodeid,
            "tileid": "",
            "data": {nodeid: {"url": ""}},
        }
        tile1 = Tile(data_without_label)
        url.pre_structure_tile_data(tile1, nodeid)
        self.assertIsNotNone(tile1.data[nodeid])
        self.assertTrue("url_label" in tile1.data[nodeid])
        self.assertFalse(tile1.data[nodeid]["url_label"])


class ResourceInstanceListDataTypeTests(ArchesTestCase):
    def displayname(self, context=None):
        return str(self.name)

    @patch("arches.app.models.resource.Resource.displayname", displayname)
    def test_to_json(self):
        # The bundled querysets application ships its own resource-instance
        # datatypes, which DataTypeFactory prefers over these whenever it is
        # installed (as it is in tests.test_settings). Instantiate arches' own
        # implementation so this test keeps asserting arches' own contract.
        ri_list = ResourceInstanceListDataType(
            DDataType.objects.get(datatype="resource-instance-list")
        )

        dummy_node = Node(pk=uuid.uuid4())
        graph = GraphModel.objects.create(isresource=True)
        lifecycle = ResourceInstanceLifecycle.objects.get(
            pk=settings.DEFAULT_RESOURCE_INSTANCE_LIFECYCLE_ID
        )
        state = lifecycle.resource_instance_lifecycle_states.first()
        resource1 = ResourceInstance.objects.create(
            graph=graph, resource_instance_lifecycle_state=state, name="ONE"
        )
        resource2 = ResourceInstance.objects.create(
            graph=graph, resource_instance_lifecycle_state=state, name="TWO"
        )
        tile = Tile(
            {
                "resourceinstance_id": uuid.uuid4(),
                "nodegroup_id": str(dummy_node.pk),
                "tileid": "",
                "data": {
                    str(dummy_node.pk): [
                        {
                            "resourceId": str(resource1.pk),
                            "relationship": "",
                            "inverseRelationship": "",
                        },
                        {
                            "resourceId": str(resource2.pk),
                            "relationship": "",
                            "inverseRelationship": "",
                        },
                    ]
                },
            }
        )

        # Was 4, is now 3, should be 1-2 after fixing:
        # https://github.com/archesproject/arches/issues/11632
        with self.assertNumQueries(3):
            json = ri_list.to_json(tile, dummy_node)
        self.assertEqual(json["@display_value"], "ONE, TWO")
        self.assertEqual(
            [inner["display_value"] for inner in json["instance_details"]],
            ["ONE", "TWO"],
        )


class ResourceInstanceLegacyKeysTests(ArchesTestCase):
    def test_transform_value_for_tile_renames_legacy_keys(self):
        ri = DataTypeFactory().get_instance("resource-instance")
        legacy = [
            {
                "resourceId": "abc",
                "ontologyProperty": "P1",
                "inverseOntologyProperty": "P2",
                "resourceXresourceId": "",
            }
        ]
        for value in (json.dumps(legacy), legacy):
            with self.subTest(value=type(value).__name__):
                self.assertEqual(
                    ri.transform_value_for_tile(copy.deepcopy(value)),
                    [
                        {
                            "resourceId": "abc",
                            "relationship": "P1",
                            "inverseRelationship": "P2",
                            "resourceXresourceId": "",
                        }
                    ],
                )

    def test_rename_legacy_relationship_keys_prefers_new_keys(self):
        ri = DataTypeFactory().get_instance("resource-instance")
        value = [{"relationship": "new", "ontologyProperty": "old"}]
        self.assertEqual(
            ri.rename_legacy_relationship_keys(value), [{"relationship": "new"}]
        )


class ResourceInstanceValidateNodeTests(ArchesTestCase):
    def validate_node(self, config, datatype="resource-instance"):
        ri = DataTypeFactory().get_instance(datatype)
        ri.validate_node(SimpleNamespace(config=config))

    def test_relationship_sources_are_valid(self):
        for datatype in ("resource-instance", "resource-instance-list"):
            for relationship_source in ("ontology", "concept", "reference"):
                with self.subTest(datatype=datatype, source=relationship_source):
                    self.validate_node(
                        {"graphs": [{"relationshipSource": relationship_source}]},
                        datatype,
                    )

    def test_invalid_relationship_source_is_rejected(self):
        invalid_configs = {
            "unknown source": {"graphs": [{"relationshipSource": "ontology-property"}]},
            "missing source": {"graphs": [{"graphid": "abc"}]},
            "empty source": {"graphs": [{"relationshipSource": ""}]},
            "null source": {"graphs": [{"relationshipSource": None}]},
            "one invalid entry": {
                "graphs": [
                    {"relationshipSource": "concept"},
                    {"relationshipSource": "bogus"},
                ]
            },
            "entry is not a dict": {"graphs": ["concept"]},
            "no config": None,
        }
        for name, config in invalid_configs.items():
            with self.subTest(name):
                with self.assertRaises(GraphValidationError):
                    self.validate_node(config)


class LanguageDataTypeTests(ArchesTestCase):
    def setUp(self):
        self.language = DataTypeFactory().get_instance("language")
        self.language.__dict__.pop("_options_index", None)

    def test_validate(self):
        no_errors = self.language.validate("en")
        self.assertEqual(len(no_errors), 0)

        some_errors = self.language.validate("jc")
        self.assertEqual(len(some_errors), 1)

    def test_get_display_value_none_no_query(self):
        node = Node()
        tile = TileModel(data={str(node.pk): None})
        with self.assertNumQueries(0):
            self.assertEqual(self.language.get_display_value(tile, node), "")

    def test_tile_transform(self):
        # One query builds the index, and the unknown "jc" rebuilds it once
        with self.assertNumQueries(2):
            tile_value = self.language.transform_value_for_tile("en")
            self.assertEqual(tile_value, "en")

            tile_value_none = self.language.transform_value_for_tile("jc")
            self.assertIsNone(tile_value_none)

            tile_value_from_name = self.language.transform_value_for_tile("English")
            self.assertEqual(tile_value_from_name, "en")

    def test_language_added_after_the_index_was_built_is_found(self):
        self.assertIsNone(self.language.transform_value_for_tile("ga"))
        Language.objects.create(code="ga", name="Irish", default_direction="ltr")

        self.assertEqual(self.language.transform_value_for_tile("ga"), "ga")
        self.assertEqual(self.language.validate("Irish"), [])

class UserDataTypeTests(ArchesTestCase):
    def setUp(self):
        self.user_datatype = DataTypeFactory().get_instance("user")

    def test_lookup_accepts_string_id(self):
        admin = User.objects.get(username="admin")
        self.assertEqual(
            self.user_datatype.transform_value_for_tile(str(admin.pk)), admin.pk
        )

    def test_lookup_finds_user_created_after_first_lookup(self):
        self.user_datatype.validate("admin")
        new_user = User.objects.create(username="created-later")
        self.assertEqual(self.user_datatype.validate("created-later"), [])
        self.assertEqual(
            self.user_datatype.transform_value_for_tile("created-later"), new_user.pk
        )
