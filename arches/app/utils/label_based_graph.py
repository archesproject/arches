from arches.app.utils.decorators import deprecated
from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models import models

RESOURCE_ID_KEY = "@resource_id"
NODE_ID_KEY = "@node_id"
TILE_ID_KEY = "@tile_id"
VALUE_KEY = "@value"

NON_DATA_COLLECTING_NODE = "NON_DATA_COLLECTING_NODE"


class LabelBasedNode(object):
    def __init__(self, name, node_id, tile_id, value, cardinality=None):
        self.name = name
        self.node_id = node_id
        self.tile_id = tile_id
        self.cardinality = cardinality
        self.value = value
        self.child_nodes = []

    def is_empty(self):
        is_empty = True

        if self.value and self.value is not NON_DATA_COLLECTING_NODE:
            is_empty = False
        else:
            for child_node in self.child_nodes:
                if not child_node.is_empty():
                    is_empty = False

        return is_empty

    def as_json(
        self, compact=False, include_empty_nodes=True, include_hidden_nodes=True
    ):
        display_data = {}

        if not include_hidden_nodes:
            card = models.CardModel.objects.filter(nodegroup_id=self.node_id).first()
            try:
                if not card.visible:
                    return None
            except AttributeError:
                pass

        for child_node in self.child_nodes:
            formatted_node = child_node.as_json(
                compact=compact,
                include_empty_nodes=include_empty_nodes,
                include_hidden_nodes=include_hidden_nodes,
            )

            if formatted_node is not None:
                formatted_node_name, formatted_node_value = formatted_node.popitem()

                if include_empty_nodes or not child_node.is_empty():
                    previous_val = display_data.get(formatted_node_name)
                    cardinality = child_node.cardinality

                    # let's handle multiple identical node names
                    if not previous_val:
                        should_create_new_array = (
                            cardinality == "n" and self.tile_id != child_node.tile_id
                        )
                        display_data[formatted_node_name] = (
                            [formatted_node_value]
                            if should_create_new_array
                            else formatted_node_value
                        )
                    elif isinstance(previous_val, list):
                        display_data[formatted_node_name].append(formatted_node_value)
                    else:
                        display_data[formatted_node_name] = [
                            previous_val,
                            formatted_node_value,
                        ]

        if compact and display_data:
            if self.value is not NON_DATA_COLLECTING_NODE:
                display_data[VALUE_KEY] = self.value
        elif compact and not display_data:  # if compact and no child nodes
            display_data = self.value
        elif not compact:
            display_data[NODE_ID_KEY] = self.node_id
            display_data[TILE_ID_KEY] = self.tile_id
            display_data[VALUE_KEY] = self.value

        return {self.name: display_data}


class NodeTileIndex(object):
    """
    For each node, indexes the tiles that hold it by tile id and by parent
    tile id, so that `_build_graph` can find the tiles that are a given tile
    or its child tiles without comparing the given tile to every tile that
    holds the node.
    """

    def __init__(self, node_ids_to_tiles_reference):
        self.node_ids_to_tiles_reference = node_ids_to_tiles_reference
        self._indexes = {}

    def get_tile_and_child_tiles(self, node_id, input_tile):
        """
        Returns the tiles holding `node_id` that are `input_tile` or have it
        as their parent tile, in the order of node_ids_to_tiles_reference.
        If no tile holds `node_id`, returns `[input_tile]`.
        """
        tiles = self.node_ids_to_tiles_reference.get(node_id)
        if tiles is None:
            return [input_tile]

        if input_tile.pk is None:
            # Unsaved model instances only equal themselves.
            return [
                tile
                for tile in tiles
                if tile == input_tile or tile.parenttile == input_tile
            ]

        index = self._indexes.get(node_id)
        if index is None:
            index = {}
            for position, tile in enumerate(tiles):
                for key in {tile.pk, tile.parenttile_id}:
                    if key is not None:
                        index.setdefault(key, []).append(position)
            self._indexes[node_id] = index

        positions = index.get(input_tile.pk)
        if positions is None:
            return []
        return [tiles[position] for position in positions]


class LabelBasedGraph(object):
    @staticmethod
    def generate_node_ids_to_tiles_reference_and_nodegroup_cardinality_reference(
        resource,
    ):
        """
        Builds a reference of all nodes in a in a given resource,
        paired with a list of tiles in which they exist
        """
        node_ids_to_tiles_reference = {}
        nodegroupids = set()

        for tile in resource.tiles:
            nodegroupids.add(str(tile.nodegroup_id))
            node_ids = list(tile.data.keys())

            if str(tile.nodegroup_id) not in node_ids:
                node_ids.append(str(tile.nodegroup_id))

            for node_id in node_ids:
                tile_list = node_ids_to_tiles_reference.get(node_id, [])
                tile_list.append(tile)
                node_ids_to_tiles_reference[node_id] = tile_list

        nodegroup_cardinality = models.NodeGroup.objects.filter(
            pk__in=nodegroupids
        ).values("nodegroupid", "cardinality")
        nodegroup_cardinality_reference = {
            str(nodegroup["nodegroupid"]): nodegroup["cardinality"]
            for nodegroup in nodegroup_cardinality
        }

        return node_ids_to_tiles_reference, nodegroup_cardinality_reference

    @classmethod
    def from_tile(
        cls,
        tile,
        node_ids_to_tiles_reference,
        nodegroup_cardinality_reference=None,
        datatype_factory=None,
        node_cache=None,
        compact=False,
        hide_empty_nodes=False,
        as_json=True,
        child_nodes_cache=None,
        node_tile_index=None,
    ):
        """
        Generates a label-based graph from a given tile
        """
        if not datatype_factory:
            datatype_factory = DataTypeFactory()

        if node_cache is None:  # need explicit None comparison
            node_cache = {}

        if child_nodes_cache is None:
            child_nodes_cache = {}

        if node_tile_index is None:
            node_tile_index = NodeTileIndex(node_ids_to_tiles_reference)

        nodegroup_id = tile.nodegroup_id

        node = node_cache.get(nodegroup_id)
        if not node:
            node = models.Node.objects.get(pk=nodegroup_id)
            node_cache[nodegroup_id] = node

        graph = cls._build_graph(
            input_node=node,
            input_tile=tile,
            parent_tree=None,
            node_ids_to_tiles_reference=node_ids_to_tiles_reference,
            nodegroup_cardinality_reference=nodegroup_cardinality_reference,
            node_cache=node_cache,
            datatype_factory=datatype_factory,
            child_nodes_cache=child_nodes_cache,
            node_tile_index=node_tile_index,
        )

        return (
            graph.as_json(include_empty_nodes=bool(not hide_empty_nodes))
            if as_json
            else graph
        )

    @classmethod
    def from_resource(
        cls,
        resource,
        datatype_factory=None,
        node_cache=None,
        compact=False,
        hide_empty_nodes=False,
        as_json=True,
        user=None,
        perm=None,
        hide_hidden_nodes=False,
        child_nodes_cache=None,
    ):
        """
        Generates a label-based graph from a given resource
        """
        if not datatype_factory:
            datatype_factory = DataTypeFactory()

        if node_cache is None:  # need explicit None comparison
            node_cache = {}

        # Every tile of a nodegroup walks the same nodes, so look up each
        # node's children once per call rather than once per tile.
        if child_nodes_cache is None:
            child_nodes_cache = {}

        if not resource.tiles:
            resource.load_tiles(user, perm)

        (
            node_ids_to_tiles_reference,
            nodegroup_cardinality_reference,
        ) = cls.generate_node_ids_to_tiles_reference_and_nodegroup_cardinality_reference(
            resource=resource
        )

        # Index the tiles once, so that each tile's build looks up its own
        # and its child tiles instead of scanning all tiles of each node.
        node_tile_index = NodeTileIndex(node_ids_to_tiles_reference)

        root_label_based_node = LabelBasedNode(
            name=None, node_id=None, tile_id=None, value=None, cardinality=None
        )

        for tile in resource.tiles:
            label_based_graph = LabelBasedGraph.from_tile(
                tile=tile,
                node_ids_to_tiles_reference=node_ids_to_tiles_reference,
                nodegroup_cardinality_reference=nodegroup_cardinality_reference,
                datatype_factory=datatype_factory,
                node_cache=node_cache,
                compact=compact,
                hide_empty_nodes=hide_empty_nodes,
                as_json=False,
                child_nodes_cache=child_nodes_cache,
                node_tile_index=node_tile_index,
            )

            if label_based_graph:
                root_label_based_node.child_nodes.append(label_based_graph)

        if as_json:
            root_label_based_node_json = root_label_based_node.as_json(
                compact=compact,
                include_empty_nodes=bool(not hide_empty_nodes),
                include_hidden_nodes=bool(not hide_hidden_nodes),
            )

            _dummy_resource_name, resource_graph = root_label_based_node_json.popitem()

            # removes unneccesary ( None ) top-node values
            if resource_graph:
                for key in [NODE_ID_KEY, TILE_ID_KEY, VALUE_KEY]:
                    if key in resource_graph:
                        resource_graph.pop(key)

            return resource_graph
        else:  # pragma: no cover
            return root_label_based_node

    @classmethod
    @deprecated
    def from_resources(
        cls, resources, compact=False, hide_empty_nodes=False, as_json=True
    ):
        """
        Generates a list of label-based graph from given resources
        """

        datatype_factory = DataTypeFactory()
        node_cache = {}
        child_nodes_cache = {}

        resource_label_based_graphs = []

        for resource in resources:
            resource_label_based_graph = cls.from_resource(
                resource=resource,
                datatype_factory=datatype_factory,
                node_cache=node_cache,
                compact=compact,
                hide_empty_nodes=hide_empty_nodes,
                as_json=as_json,
                child_nodes_cache=child_nodes_cache,
            )

            resource_label_based_graph[RESOURCE_ID_KEY] = str(resource.pk)
            resource_label_based_graphs.append(resource_label_based_graph)

        return resource_label_based_graphs

    @classmethod
    def _get_display_value(cls, tile, node, datatype_factory):
        display_value = None

        # if the node is unable to collect data, let's explicitly say so
        if datatype_factory.datatypes[node.datatype].defaultwidget is None:
            display_value = NON_DATA_COLLECTING_NODE
        elif tile.data:
            datatype = datatype_factory.get_instance(node.datatype)

            # `get_display_value` varies between datatypes,
            # so let's handle errors here instead of nullguarding all models
            try:
                display_value = datatype.get_display_value(tile=tile, node=node)
            except:  # pragma: no cover
                pass

        return display_value

    @classmethod
    def _build_graph(
        cls,
        input_node,
        input_tile,
        parent_tree,
        node_ids_to_tiles_reference,
        nodegroup_cardinality_reference,
        node_cache,
        datatype_factory,
        child_nodes_cache=None,
        node_tile_index=None,
    ):
        if child_nodes_cache is None:
            child_nodes_cache = {}

        if node_tile_index is None:
            node_tile_index = NodeTileIndex(node_ids_to_tiles_reference)

        def get_direct_child_nodes(node):
            child_nodes = child_nodes_cache.get(node.pk)
            if child_nodes is None:
                child_nodes = node.get_direct_child_nodes()
                child_nodes_cache[node.pk] = child_nodes
            return child_nodes

        def is_valid_semantic_node(node, tile):
            if node.datatype == "semantic":
                child_nodes = get_direct_child_nodes(node)
                semantic_child_nodes = [
                    child_node
                    for child_node in child_nodes
                    if child_node.datatype == "semantic"
                ]
                non_semantic_child_nodes = [
                    child_node
                    for child_node in child_nodes
                    if child_node.datatype != "semantic"
                ]

                for non_semantic_child_node in non_semantic_child_nodes:
                    if (
                        str(non_semantic_child_node.pk) in tile.data
                        or str(non_semantic_child_node.pk)
                        in node_ids_to_tiles_reference
                    ):
                        return True

                has_valid_child_semantic_node = False

                for semantic_child_node in semantic_child_nodes:
                    if is_valid_semantic_node(semantic_child_node, tile):
                        has_valid_child_semantic_node = True

                return has_valid_child_semantic_node

        for associated_tile in node_tile_index.get_tile_and_child_tiles(
            str(input_node.pk), input_tile
        ):
            parent_tile = associated_tile.parenttile

            if (
                is_valid_semantic_node(input_node, associated_tile)
                or str(input_node.pk) in associated_tile.data
            ):
                label_based_node = LabelBasedNode(
                    name=input_node.name,
                    node_id=str(input_node.pk),
                    tile_id=str(associated_tile.pk),
                    value=cls._get_display_value(
                        tile=associated_tile,
                        node=input_node,
                        datatype_factory=datatype_factory,
                    ),
                    cardinality=nodegroup_cardinality_reference.get(
                        str(associated_tile.nodegroup_id)
                    ),
                )

                if not parent_tree:  # if top node and
                    if not parent_tile:  # if not top node in separate card
                        parent_tree = label_based_node
                else:
                    parent_tree.child_nodes.append(label_based_node)

                for child_node in get_direct_child_nodes(input_node):
                    if not node_cache.get(child_node.pk):
                        node_cache[child_node.pk] = child_node

                    cls._build_graph(
                        input_node=child_node,
                        input_tile=associated_tile,
                        parent_tree=label_based_node,
                        node_ids_to_tiles_reference=node_ids_to_tiles_reference,
                        nodegroup_cardinality_reference=nodegroup_cardinality_reference,
                        node_cache=node_cache,
                        datatype_factory=datatype_factory,
                        child_nodes_cache=child_nodes_cache,
                        node_tile_index=node_tile_index,
                    )

        return parent_tree
