from collections import ChainMap
from copy import deepcopy

from unittest import mock, TestCase

from django.db.models import Model

from arches.app.models import models
from arches.app.models.tile import Tile
from arches.app.models.resource import Resource
from arches.app.utils.label_based_graph import (
    LabelBasedGraph,
    LabelBasedNode,
    NodeTileLookup,
    NODE_ID_KEY,
    TILE_ID_KEY,
    VALUE_KEY,
    NON_DATA_COLLECTING_NODE,
)

# these tests can be run from the command line via
# python manage.py test tests.utils.label_based_graph_test --settings="tests.test_settings"


class LabelBasedNodeTests(TestCase):
    @classmethod
    def setUp(cls):
        cls.test_node = LabelBasedNode(
            name="test_node_name",
            node_id="test_node_node_id",
            tile_id="test_node_tile_id",
            value="test_node_value",
        )

        cls.test_node_json_data = {
            NODE_ID_KEY: cls.test_node.node_id,
            TILE_ID_KEY: cls.test_node.tile_id,
            VALUE_KEY: cls.test_node.value,
        }

        cls.empty_node = LabelBasedNode(
            name="empty_node_name",
            node_id="empty_node_node_id",
            tile_id="empty_node_tile_id",
            value=None,
        )

        cls.child_node_1 = LabelBasedNode(
            name="child_node_val",
            node_id="child_node_node_id",
            tile_id="child_node_tile_id",
            value="child_node_value",
        )

        cls.child_node_2 = LabelBasedNode(
            name="child_node_val",
            node_id="child_node_node_id",
            tile_id="child_node_tile_id",
            value="child_node_value",
        )

        cls.child_node_3 = LabelBasedNode(
            name="child_node_val",
            node_id="child_node_node_id",
            tile_id="child_node_tile_id",
            value="child_node_value",
        )

    def test_is_empty_with_node_with_child_nodes(self):
        self.empty_node.child_nodes.append(self.test_node)
        self.assertFalse(self.empty_node.is_empty())

    def test_is_node_empty_with_empty_node(self):
        self.assertTrue(self.empty_node.is_empty())

    def test_as_json(self):
        self.assertEqual(
            self.test_node.as_json(), {self.test_node.name: self.test_node_json_data}
        )

    def test_as_json_compact(self):
        self.assertEqual(
            self.test_node.as_json(compact=True),
            {self.test_node.name: self.test_node.value},
        )

    def test_as_json_compact_data_collecting_node_with_child(self):
        self.test_node.child_nodes.append(self.child_node_1)

        self.assertEqual(
            self.test_node.as_json(compact=True),
            {
                self.test_node.name: {
                    self.child_node_1.name: self.child_node_1.value,
                    VALUE_KEY: self.test_node.value,
                }
            },
        )

    def test_as_json_single_child_node(self):
        self.test_node.child_nodes.append(self.child_node_1)

        self.test_node_json_data[self.child_node_1.name] = {
            NODE_ID_KEY: self.child_node_1.node_id,
            TILE_ID_KEY: self.child_node_1.tile_id,
            VALUE_KEY: self.child_node_1.value,
        }

        self.assertEqual(
            self.test_node.as_json(), {self.test_node.name: self.test_node_json_data}
        )

    def test_as_json_two_child_nodes(self):
        self.test_node.child_nodes.append(self.child_node_1)
        self.test_node.child_nodes.append(self.child_node_2)

        self.test_node_json_data[self.child_node_1.name] = [
            {
                NODE_ID_KEY: self.child_node_1.node_id,
                TILE_ID_KEY: self.child_node_1.tile_id,
                VALUE_KEY: self.child_node_1.value,
            },
            {
                NODE_ID_KEY: self.child_node_2.node_id,
                TILE_ID_KEY: self.child_node_2.tile_id,
                VALUE_KEY: self.child_node_2.value,
            },
        ]

        self.assertEqual(
            self.test_node.as_json(), {self.test_node.name: self.test_node_json_data}
        )

    def test_as_json_many_child_nodes(self):
        self.test_node.child_nodes.append(self.child_node_1)
        self.test_node.child_nodes.append(self.child_node_2)
        self.test_node.child_nodes.append(self.child_node_3)

        self.test_node_json_data[self.child_node_1.name] = [
            {
                NODE_ID_KEY: self.child_node_1.node_id,
                TILE_ID_KEY: self.child_node_1.tile_id,
                VALUE_KEY: self.child_node_1.value,
            },
            {
                NODE_ID_KEY: self.child_node_2.node_id,
                TILE_ID_KEY: self.child_node_2.tile_id,
                VALUE_KEY: self.child_node_2.value,
            },
            {
                NODE_ID_KEY: self.child_node_3.node_id,
                TILE_ID_KEY: self.child_node_3.tile_id,
                VALUE_KEY: self.child_node_3.value,
            },
        ]

        self.assertEqual(
            self.test_node.as_json(), {self.test_node.name: self.test_node_json_data}
        )


class LabelBasedGraphTests(TestCase):
    @classmethod
    def setUp(cls):
        cls.node_1 = LabelBasedNode(
            name="node_1_val",
            node_id="node_1_node_id",
            tile_id="node_1_tile_id",
            value="node_1_value",
        )
        cls.node_2 = LabelBasedNode(
            name="node_2_val",
            node_id="node_2_node_id",
            tile_id="node_2_tile_id",
            value=None,
        )

    @mock.patch("arches.app.utils.label_based_graph.models.NodeGroup")
    def test_generate_node_ids_to_tiles_reference_and_nodegroup_cardinality_reference(
        self, mock_NodeGroup
    ):
        mock_tile = mock.Mock(
            data={self.node_1.node_id: "test_val"}, nodegroup_id=self.node_1.node_id
        )
        mock_cardinality = "1"

        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": mock_tile.nodegroup_id, "cardinality": mock_cardinality}
        ]

        (
            node_ids_to_tiles_reference,
            nodegroup_cardinality_reference,
        ) = LabelBasedGraph.generate_node_ids_to_tiles_reference_and_nodegroup_cardinality_reference(
            resource=mock.Mock(tiles=[mock_tile])
        )

        self.assertEqual(
            mock_tile, node_ids_to_tiles_reference.get(self.node_1.node_id)[0]
        )
        self.assertEqual(
            nodegroup_cardinality_reference, {mock_tile.nodegroup_id: mock_cardinality}
        )

    @mock.patch.object(LabelBasedGraph, "_build_graph", side_effect=None)
    def test_from_tile(self, mock__build_graph):
        with mock.patch(
            "arches.app.utils.label_based_graph.models.Node", return_value=None
        ):
            LabelBasedGraph.from_tile(
                tile=mock.Mock(nodegroup_id=1), node_ids_to_tiles_reference=mock.Mock()
            )
            mock__build_graph.assert_called_once()


class NodeTileLookupTests(TestCase):
    def setUp(self):
        self.node_id = "node_id"
        self.parent_tile = models.TileModel(data={})
        self.child_tile = models.TileModel(data={}, parenttile=self.parent_tile)
        self.other_tile = models.TileModel(data={})

    def test_returns_input_tile_when_no_tile_holds_node(self):
        lookup = NodeTileLookup({})

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, self.parent_tile),
            [self.parent_tile],
        )

    def test_returns_tile_and_child_tiles_in_original_order(self):
        lookup = NodeTileLookup(
            {self.node_id: [self.child_tile, self.other_tile, self.parent_tile]}
        )

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, self.parent_tile),
            [self.child_tile, self.parent_tile],
        )

    def test_returns_no_tiles_when_input_tile_is_not_indexed(self):
        lookup = NodeTileLookup({self.node_id: [self.other_tile]})

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, self.parent_tile), []
        )

    def test_compares_unsaved_input_tile_by_identity(self):
        unsaved_tile = models.TileModel(tileid=None, data={})
        unsaved_child_tile = models.TileModel(data={}, parenttile=unsaved_tile)
        other_unsaved_tile = models.TileModel(tileid=None, data={})
        lookup = NodeTileLookup(
            {self.node_id: [other_unsaved_tile, unsaved_tile, unsaved_child_tile]}
        )

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, unsaved_tile),
            [unsaved_tile, unsaved_child_tile],
        )

    def test_matches_string_parent_tile_id_to_uuid_tile_id(self):
        child_tile = models.TileModel(data={}, parenttile_id=str(self.parent_tile.pk))
        lookup = NodeTileLookup({self.node_id: [self.parent_tile, child_tile]})

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, self.parent_tile),
            [self.parent_tile, child_tile],
        )

    def test_matches_uuid_parent_tile_id_to_string_tile_id(self):
        parent_tile = models.TileModel(tileid=str(self.parent_tile.pk), data={})
        lookup = NodeTileLookup({self.node_id: [parent_tile, self.child_tile]})

        self.assertEqual(
            lookup.get_tile_and_child_tiles(self.node_id, parent_tile),
            [parent_tile, self.child_tile],
        )


@mock.patch("arches.app.utils.label_based_graph.models.NodeGroup")
@mock.patch("arches.app.utils.label_based_graph.models.Node")
class LabelBasedGraph_FromResourceTests(TestCase):
    @classmethod
    def setUp(cls):
        cls.parent_nodegroup = models.NodeGroup()
        cls.nodegroup = models.NodeGroup(parentnodegroup=cls.parent_nodegroup)
        cls.grouping_node = models.Node(
            datatype="semantic", name="Test Node Grouping", nodegroup=cls.nodegroup
        )
        cls.string_node = models.Node(
            datatype="string", name="Test Node", nodegroup=cls.nodegroup
        )
        cls.grouping_tile = models.TileModel(
            data={}, nodegroup_id=str(cls.grouping_node.pk)
        )
        cls.string_tile = models.TileModel(
            data={
                str(cls.string_node.pk): {
                    "en": {"value": "value_1", "direction": "ltr"}
                }
            },
            nodegroup_id=str(cls.string_node.pk),
        )
        cls.hidden_card = models.CardModel(nodegroup=cls.nodegroup, visible=False)

        # let's mock Resource since it's minimally used
        # and complex to get `displayname`
        cls.test_resource = mock.Mock(displayname="Test Resource", tiles=[])

    def test_smoke(self, mock_Node, mock_NodeGroup):
        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(label_based_graph, {})

    def test_handles_node_with_single_value(self, mock_Node, mock_NodeGroup):
        mock_Node.objects.get.return_value = self.string_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "1"}
        ]

        self.test_resource.tiles.append(self.string_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.string_node.name: {
                    NODE_ID_KEY: str(self.string_node.pk),
                    TILE_ID_KEY: str(self.string_tile.pk),
                    VALUE_KEY: self.string_tile.data[str(self.string_node.pk)]["en"][
                        "value"
                    ],
                },
            },
        )

    def test_handles_node_with_multiple_values(self, mock_Node, mock_NodeGroup):
        mock_Node.objects.get.return_value = self.string_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "1"}
        ]

        duplicate_node_tile = models.TileModel(
            data={
                str(self.string_node.pk): {
                    "en": {"value": "value_2", "direction": "ltr"}
                }
            },
            nodegroup_id=str(self.string_node.pk),
        )

        self.test_resource.tiles.append(self.string_tile)
        self.test_resource.tiles.append(duplicate_node_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.string_node.name: [
                    {
                        NODE_ID_KEY: str(self.string_node.pk),
                        TILE_ID_KEY: str(self.string_tile.pk),
                        VALUE_KEY: self.string_tile.data[str(self.string_node.pk)][
                            "en"
                        ]["value"],
                    },
                    {
                        NODE_ID_KEY: str(self.string_node.pk),
                        TILE_ID_KEY: str(duplicate_node_tile.pk),
                        VALUE_KEY: duplicate_node_tile.data[str(self.string_node.pk)][
                            "en"
                        ]["value"],
                    },
                ],
            },
        )

    def test_semantic_node_with_child(self, mock_Node, mock_NodeGroup):
        mock_Node.objects.get.return_value = self.grouping_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "1"}
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )

        self.grouping_tile.data = {
            str(self.string_node.pk): {"en": {"value": "value_2", "direction": "ltr"}}
        }
        self.test_resource.tiles.append(self.grouping_tile)
        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.grouping_node.name: {
                    NODE_ID_KEY: str(self.grouping_node.pk),
                    TILE_ID_KEY: str(self.grouping_tile.pk),
                    VALUE_KEY: NON_DATA_COLLECTING_NODE,
                    self.string_node.name: {
                        NODE_ID_KEY: str(self.string_node.pk),
                        TILE_ID_KEY: str(self.grouping_tile.pk),
                        VALUE_KEY: self.grouping_tile.data[str(self.string_node.pk)][
                            "en"
                        ]["value"],
                    },
                },
            },
        )

    def test_handles_node_grouped_in_separate_card(self, mock_Node, mock_NodeGroup):
        mock_Node.objects.get.side_effect = [self.grouping_node, self.string_node]
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "1"},
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "1"},
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )

        self.string_tile.parenttile = self.grouping_tile

        self.test_resource.tiles.append(self.grouping_tile)
        self.test_resource.tiles.append(self.string_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.grouping_node.name: {
                    NODE_ID_KEY: str(self.grouping_node.pk),
                    TILE_ID_KEY: str(self.grouping_tile.pk),
                    VALUE_KEY: NON_DATA_COLLECTING_NODE,
                    self.string_node.name: {
                        NODE_ID_KEY: str(self.string_node.pk),
                        TILE_ID_KEY: str(self.string_tile.pk),
                        VALUE_KEY: self.string_tile.data[str(self.string_node.pk)][
                            "en"
                        ]["value"],
                    },
                },
            },
        )

    def test_handles_node_grouped_in_separate_card_with_cardinality_n(
        self, mock_Node, mock_NodeGroup
    ):
        mock_Node.objects.get.side_effect = [self.grouping_node, self.string_node]
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "1"},
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "n"},
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )

        self.string_tile.parenttile = self.grouping_tile

        self.test_resource.tiles.append(self.grouping_tile)
        self.test_resource.tiles.append(self.string_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.grouping_node.name: {
                    NODE_ID_KEY: str(self.grouping_node.pk),
                    TILE_ID_KEY: str(self.grouping_tile.pk),
                    VALUE_KEY: NON_DATA_COLLECTING_NODE,
                    self.string_node.name: [
                        {
                            NODE_ID_KEY: str(self.string_node.pk),
                            TILE_ID_KEY: str(self.string_tile.pk),
                            VALUE_KEY: self.string_tile.data[str(self.string_node.pk)][
                                "en"
                            ]["value"],
                        }
                    ],
                },
            },
        )

    def test_handles_empty_node_grouped_in_separate_card_with_cardinality_n(
        self, mock_Node, mock_NodeGroup
    ):
        mock_Node.objects.get.side_effect = [self.grouping_node, self.string_node]
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "1"},
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "n"},
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )

        self.string_tile.parenttile = self.grouping_tile

        self.test_resource.tiles.append(self.grouping_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {},
        )

    @mock.patch("arches.app.utils.label_based_graph.models.CardModel")
    def test_handle_hidden_nodes(self, mock_CardModel, mock_Node, mock_NodeGroup):
        filter_mock = mock.MagicMock()

        def filter_side_effect(nodegroup_id=None):
            if nodegroup_id:
                return filter_mock
            return mock.MagicMock()

        mock_CardModel.objects.filter.side_effect = filter_side_effect
        filter_mock.first.return_value = self.hidden_card
        mock_Node.objects.get.return_value = self.string_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "1"}
        ]

        self.test_resource.tiles.append(self.string_tile)

        label_based_graph = LabelBasedGraph.from_resource(
            self.test_resource,
            compact=False,
            hide_empty_nodes=False,
            hide_hidden_nodes=True,
        )

        self.assertEqual(label_based_graph, {})

    def test_looks_up_child_nodes_once_per_node(self, mock_Node, mock_NodeGroup):
        mock_Node.objects.get.return_value = self.grouping_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "n"}
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )
        self.string_node.get_direct_child_nodes = mock.Mock(return_value=[])

        for i in range(3):
            self.test_resource.tiles.append(
                models.TileModel(
                    data={
                        str(self.string_node.pk): {
                            "en": {"value": f"value_{i}", "direction": "ltr"}
                        }
                    },
                    nodegroup_id=str(self.grouping_node.pk),
                )
            )

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=False, hide_empty_nodes=False
        )

        self.assertEqual(len(label_based_graph[self.grouping_node.name]), 3)
        self.grouping_node.get_direct_child_nodes.assert_called_once()
        self.string_node.get_direct_child_nodes.assert_called_once()

    def test_child_tiles_in_separate_card_keep_their_order(
        self, mock_Node, mock_NodeGroup
    ):
        nodes_by_id = {
            str(self.grouping_node.pk): self.grouping_node,
            str(self.string_node.pk): self.string_node,
        }
        mock_Node.objects.get.side_effect = lambda pk: nodes_by_id[str(pk)]
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "n"},
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "n"},
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )
        self.string_node.get_direct_child_nodes = mock.Mock(return_value=[])

        def make_grouping_tile():
            return models.TileModel(data={}, nodegroup_id=str(self.grouping_node.pk))

        def make_string_tile(value, parent_tile):
            return models.TileModel(
                data={
                    str(self.string_node.pk): {
                        "en": {"value": value, "direction": "ltr"}
                    }
                },
                nodegroup_id=str(self.string_node.pk),
                parenttile=parent_tile,
            )

        first_grouping_tile = make_grouping_tile()
        second_grouping_tile = make_grouping_tile()
        self.test_resource.tiles.extend(
            [
                first_grouping_tile,
                make_string_tile("first_a", first_grouping_tile),
                second_grouping_tile,
                make_string_tile("second_a", second_grouping_tile),
                make_string_tile("first_b", first_grouping_tile),
            ]
        )

        label_based_graph = LabelBasedGraph.from_resource(
            resource=self.test_resource, compact=True, hide_empty_nodes=False
        )

        self.assertEqual(
            label_based_graph,
            {
                self.grouping_node.name: [
                    {self.string_node.name: ["first_a", "first_b"]},
                    {self.string_node.name: ["second_a"]},
                ]
            },
        )

    def test_does_not_load_parent_tiles(self, mock_Node, mock_NodeGroup):
        nodes_by_id = {
            str(self.grouping_node.pk): self.grouping_node,
            str(self.string_node.pk): self.string_node,
        }
        mock_Node.objects.get.side_effect = lambda pk: nodes_by_id[str(pk)]
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "n"},
            {"nodegroupid": self.string_tile.nodegroup_id, "cardinality": "n"},
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )
        self.string_node.get_direct_child_nodes = mock.Mock(return_value=[])

        grouping_tiles = [
            models.TileModel(data={}, nodegroup_id=str(self.grouping_node.pk))
            for _ in range(2)
        ]
        self.test_resource.tiles.extend(grouping_tiles)
        for i in range(10):
            self.test_resource.tiles.append(
                models.TileModel(
                    data={
                        str(self.string_node.pk): {
                            "en": {"value": f"value_{i}", "direction": "ltr"}
                        }
                    },
                    nodegroup_id=str(self.string_node.pk),
                    parenttile_id=grouping_tiles[i % 2].pk,
                )
            )

        with mock.patch.object(
            models.TileModel, "parenttile", new_callable=mock.PropertyMock
        ) as mock_parenttile:
            label_based_graph = LabelBasedGraph.from_resource(
                resource=self.test_resource, compact=True, hide_empty_nodes=False
            )

        mock_parenttile.assert_not_called()
        self.assertEqual(
            label_based_graph,
            {
                self.grouping_node.name: [
                    {self.string_node.name: [f"value_{i}" for i in range(0, 10, 2)]},
                    {self.string_node.name: [f"value_{i}" for i in range(1, 10, 2)]},
                ]
            },
        )

    def test_finds_tiles_without_comparing_every_pair_of_tiles(
        self, mock_Node, mock_NodeGroup
    ):
        mock_Node.objects.get.return_value = self.grouping_node
        mock_NodeGroup.objects.filter.return_value.values.return_value = [
            {"nodegroupid": self.grouping_tile.nodegroup_id, "cardinality": "n"}
        ]

        self.grouping_node.get_direct_child_nodes = mock.Mock(
            return_value=[self.string_node]
        )
        self.string_node.get_direct_child_nodes = mock.Mock(return_value=[])

        tile_count = 20
        for i in range(tile_count):
            self.test_resource.tiles.append(
                models.TileModel(
                    data={
                        str(self.string_node.pk): {
                            "en": {"value": f"value_{i}", "direction": "ltr"}
                        }
                    },
                    nodegroup_id=str(self.grouping_node.pk),
                )
            )

        with mock.patch.object(
            models.TileModel, "__eq__", autospec=True, side_effect=Model.__eq__
        ) as mock_eq:
            label_based_graph = LabelBasedGraph.from_resource(
                resource=self.test_resource, compact=True, hide_empty_nodes=False
            )

        self.assertEqual(
            label_based_graph[self.grouping_node.name],
            [{self.string_node.name: f"value_{i}"} for i in range(tile_count)],
        )
        # Each tile's build should not scan every other tile of its node.
        self.assertLess(mock_eq.call_count, tile_count)
