import datetime
from unittest import skipIf

from django.core.cache import caches
from django.db.models.signals import post_init
from packaging.version import Version

from arches.app.models.models import ResourceXResource
from arches.extensions.querysets.conf import settings as qs_settings
from arches.extensions.querysets.datatypes import DataTypeFactory
from arches.extensions.querysets.models import (
    GraphWithPrefetching,
    ResourceTileTree,
    TileTree,
)
from arches.extensions.querysets.utils.tests import GraphTestCase, arches_version


class PerformanceTests(GraphTestCase):
    def test_get_graph_objects(self):
        # 1: graph
        # 2: graph -> node
        # 3: graph -> node -> cardxnodexwidget
        # 4: graph -> node -> nodegroup
        # 5: graph -> node -> nodegroup -> node
        # 6: graph -> node -> nodegroup -> node -> cardxnodexwidget
        # 7: graph -> node -> nodegroup -> card
        # (8-12): 3-7 again for (depth 2 nodegroup)
        # 13: depth 3 nodegroup (none!)
        with self.assertNumQueries(13):
            GraphWithPrefetching.objects.prefetch("datatype_lookups").get()

    def test_get_resources(self):
        # Clear the value lookups to avoid flakiness.
        factory = DataTypeFactory()
        concept_dt = factory.get_instance("concept")
        concept_dt.value_lookup = {}
        concept_list_dt = factory.get_instance("concept-list")
        concept_list_dt.value_lookup = {}

        # 1: nodes
        # 2: resources
        # 3-15: test_get_graph_objects()
        # 16: tile depth 1
        # 17: resource -> resourcexresource depth 1
        # 18: resource -> resourcexresource -> to_resource
        # (17-18 are a little unfortunate, but worth it for resourcexresource prefetches.
        # 19-20: depth 2
        # 21: concept value
        # (N+1 BUG: core arches) more concept values
        with self.assertNumQueries(21):
            qs = ResourceTileTree.get_tiles("datatype_lookups")
            self.assertCountEqual(qs, [self.resource_42, self.resource_none])

    def test_get_tiles(self):
        # 1-19 from test_get_resources()
        with self.assertNumQueries(19):
            qs = TileTree.get_tiles("datatype_lookups", "datatypes_1")
            self.assertCountEqual(
                qs, [self.cardinality_1_tile, self.cardinality_1_tile_none]
            )


@skipIf(arches_version < Version("8.0"), "uses the 8.0 ResourceXResource field names")
class RelatedResourceLookupTests(GraphTestCase):
    """get_related_resources() without a primed resource-instance cache."""

    def setUp(self):
        caches[qs_settings.RESOURCE_INSTANCE_CACHE].clear()
        self.datatype = DataTypeFactory().get_instance("resource-instance")
        self.loaded_relations = 0

        def count(sender, **kwargs):
            self.loaded_relations += 1

        post_init.connect(count, sender=ResourceXResource, weak=False)
        self.addCleanup(post_init.disconnect, count, sender=ResourceXResource)

    def add_unrelated_relations(self, count):
        template = ResourceXResource.objects.filter(
            from_resource=self.resource_42
        ).first()
        now = datetime.datetime.now()
        ResourceXResource.objects.bulk_create(
            ResourceXResource(
                from_resource=self.resource_42,
                to_resource=self.resource_none,
                from_resource_graph=self.graph,
                to_resource_graph=self.graph,
                tile=template.tile,
                node=template.node,
                created=now,
                modified=now,
            )
            for _ in range(count)
        )

    def test_loads_only_relations_to_the_requested_target(self):
        self.add_unrelated_relations(50)
        relations_to_target = ResourceXResource.objects.filter(
            from_resource=self.resource_42, to_resource=self.resource_42
        ).count()
        self.loaded_relations = 0

        related = self.datatype.get_related_resources(
            [{"resourceId": str(self.resource_42.pk)}], self.resource_42
        )

        self.assertEqual(related, [self.resource_42])
        self.assertEqual(self.loaded_relations, relations_to_target)

    def test_target_without_a_relation_is_skipped(self):
        related = self.datatype.get_related_resources(
            [{"resourceId": str(self.resource_none.pk)}], self.resource_42
        )
        self.assertEqual(related, [])

    def test_unresolved_source_falls_back_to_each_target(self):
        related = self.datatype.get_related_resources(
            [{"resourceId": str(self.resource_42.pk)}], None
        )
        self.assertEqual(related, [self.resource_42])
