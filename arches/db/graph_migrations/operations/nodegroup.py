from django.utils.translation import gettext_noop as _noop

from arches.app.models import models
from arches.db.graph_migrations.operations.base import (
    _AlterRowOperation,
    _CreateRowOperation,
    _DeleteRowOperation,
)


class CreateNodeGroup(_CreateRowOperation):
    # grouping_node_id's FK is deferred, so this relies on an atomic migration.

    model = models.NodeGroup
    verbose_name = _noop("nodegroup")


class AlterNodeGroup(_AlterRowOperation):
    model = models.NodeGroup
    verbose_name = _noop("nodegroup")


class DeleteNodeGroup(_DeleteRowOperation):
    """Cascades to the nodegroup's nodes, cards, widgets and edges, but not tiles.

    Reversing recreates only the nodegroup row. Generated migrations delete those rows
    explicitly first, so their own reversals bring them back.
    """

    model = models.NodeGroup
    verbose_name = _noop("nodegroup")

    def state_forwards(self, app_label, state):
        graph = state.graph_for_write(self.graphid)
        graph["nodegroups"].pop(self._pk, None)

        gone = {"nodes": set(), "cards": set()}
        for collection in gone:
            for key, entry in list(graph.get(collection, {}).items()):
                if str(entry.get("nodegroup_id")) == self._pk:
                    gone[collection].add(key)
                    del graph[collection][key]

        for key, widget in list(graph.get("widgets", {}).items()):
            if str(widget.get("card_id")) in gone["cards"]:
                del graph["widgets"][key]

        for key, edge in list(graph.get("edges", {}).items()):
            ends = {str(edge.get("domainnode_id")), str(edge.get("rangenode_id"))}
            if ends & gone["nodes"]:
                del graph["edges"][key]
