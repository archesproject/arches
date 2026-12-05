import importlib
import uuid

from django.apps import apps
from django.db import connection

from arches.app.models.graph import Graph
from arches.app.models.models import Node, NodeGroup, PublishedGraph
from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.models.remove_empty_node_default_values_tests --settings="tests.test_settings"

migration = importlib.import_module(
    "arches.app.models.migrations.12587_remove_empty_node_default_values"
)


class RemoveEmptyNodeDefaultValuesTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.graph = Graph.objects.create_graph(name="Empty Default Values Graph")
        cls.default_values_by_alias = {
            "blank_date": "",
            "empty_list": [],
            "empty_object": {},
            "real_default": "2024-01-01",
            "blank_localized_string": {"en": {"direction": "ltr", "value": ""}},
        }
        for alias, default_value in cls.default_values_by_alias.items():
            nodegroup = NodeGroup.objects.create(
                nodegroupid=uuid.uuid4(), grouping_node_id=None
            )
            Node.objects.create(
                pk=nodegroup.pk,
                nodegroup=nodegroup,
                graph_id=cls.graph.pk,
                name=alias,
                alias=alias,
                datatype="semantic",
                istopnode=False,
                config={"defaultValue": default_value},
            )
        Graph.objects.get(pk=cls.graph.pk).publish()

    def node_configs_by_alias(self):
        return {
            node.alias: node.config
            for node in Node.objects.filter(
                graph_id=self.graph.pk, alias__in=self.default_values_by_alias
            )
        }

    def published_node_configs_by_alias(self):
        published_graph = PublishedGraph.objects.filter(
            publication_id=Graph.objects.get(pk=self.graph.pk).publication_id
        ).first()
        return {
            node["alias"]: node["config"]
            for node in published_graph.serialized_graph["nodes"]
            if node["alias"] in self.default_values_by_alias
        }

    def test_empty_default_values_are_removed_and_others_kept(self):
        with connection.schema_editor() as schema_editor:
            migration.remove_empty_node_default_values(apps, schema_editor)

        for configs_by_alias in (
            self.node_configs_by_alias(),
            self.published_node_configs_by_alias(),
        ):
            with self.subTest(configs_by_alias=configs_by_alias):
                for alias in ("blank_date", "empty_list", "empty_object"):
                    self.assertNotIn("defaultValue", configs_by_alias[alias])
                for alias in ("real_default", "blank_localized_string"):
                    self.assertEqual(
                        configs_by_alias[alias]["defaultValue"],
                        self.default_values_by_alias[alias],
                    )
