# these tests can be run from the command line via
# python manage.py test tests.commands.test_validate --settings="tests.test_settings"

from io import StringIO
from unittest.mock import patch

from django.core.management import call_command

from arches.app.const import IntegrityCheck
from arches.app.models.graph import Graph
from arches.app.models.models import (
    CardModel,
    CardXNodeXWidget,
    DDataType,
    GraphModel,
    Node,
    NodeGroup,
)
from arches.management.commands.validate import backfill_missing_widgets
from tests.base_test import ArchesTestCase


class ValidateTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        """This will probably be moved to a helper somewhere importable
        by arches applications, but just getting started."""

        super().setUpTestData()

        cls.graph = Graph.objects.create_graph(
            name="Datatype Lookups", is_resource=True
        )
        draft_graph = cls.graph.get_draft_graph()
        draft_graph.slug = "datatype_lookups"
        draft_graph.save()

        cls.graph.promote_draft_graph_to_active_graph()

        cls.top_node = Node.objects.create(
            graph=cls.graph, istopnode=True, datatype="semantic"
        )

        cls.grouping_node_1 = Node(
            graph=cls.graph, alias="datatypes-1", istopnode=False, datatype="semantic"
        )
        cls.nodegroup_1 = NodeGroup.objects.create(
            pk=cls.grouping_node_1.pk, grouping_node=cls.grouping_node_1
        )
        cls.grouping_node_1.nodegroup = cls.nodegroup_1
        cls.grouping_node_1.save()

        cls.grouping_node_n = Node(
            graph=cls.graph, alias="datatypes-n", istopnode=False, datatype="semantic"
        )
        cls.nodegroup_n = NodeGroup.objects.create(
            pk=cls.grouping_node_n.pk,
            grouping_node=cls.grouping_node_n,
            cardinality="n",
        )
        cls.grouping_node_n.nodegroup = cls.nodegroup_n
        cls.grouping_node_n.save()

        datatypes = DDataType.objects.all()
        data_nodes_1 = [
            Node(
                datatype=datatype.pk,
                alias=datatype.pk,
                name=datatype.pk,
                istopnode=False,
                nodegroup=cls.nodegroup_1,
                graph=cls.graph,
            )
            for datatype in datatypes
        ]
        data_nodes_n = [
            Node(
                datatype=datatype.pk,
                alias=datatype.pk + "-n",
                name=datatype.pk + "-n",
                istopnode=False,
                nodegroup=cls.nodegroup_n,
                graph=cls.graph,
            )
            for datatype in datatypes
        ]
        nodes = Node.objects.bulk_create(data_nodes_1 + data_nodes_n)

        cards = [
            CardModel(
                graph=cls.graph,
                nodegroup=nodegroup,
            )
            for nodegroup in [cls.nodegroup_1, cls.nodegroup_n]
        ]
        cards = CardModel.objects.bulk_create(cards)
        for i, card in enumerate(cards):
            card.sortorder = i
        CardModel.objects.bulk_update(cards, ["sortorder"])

        node_widgets = [
            CardXNodeXWidget(
                node=node,
                widget_id=cls.find_default_widget_id(node, datatypes),
                card=node.nodegroup.cardmodel_set.all()[0],
            )
            for node in [n for n in nodes if n.datatype != "semantic"]
        ]
        node_widgets = CardXNodeXWidget.objects.bulk_create(node_widgets)
        widgets_by_card = {}
        for w in node_widgets:
            widgets_by_card.setdefault(w.card_id, []).append(w)
        for card_widgets in widgets_by_card.values():
            for i, w in enumerate(card_widgets):
                w.sortorder = i
        CardXNodeXWidget.objects.bulk_update(node_widgets, ["sortorder"])

    @classmethod
    def find_default_widget_id(cls, node, datatypes):
        for datatype in datatypes:
            if node.datatype == datatype.pk:
                return datatype.defaultwidget_id
        return None

    def test_too_many_widgets_pass(self):
        out = StringIO()
        call_command(
            "validate", codes=[IntegrityCheck.TOO_MANY_WIDGETS.value], stdout=out
        )
        self.assertEqual(out.getvalue().count("PASS"), 1)

    # --- 1017: NO_WIDGETS ---

    def test_no_widgets_pass(self):
        """Nodes whose datatypes have a default widget, and that already have a
        widget record, do not trigger the check."""
        out = StringIO()
        call_command("validate", codes=[IntegrityCheck.NO_WIDGETS.value], stdout=out)
        self.assertIn("PASS", out.getvalue())

    def test_no_widgets_reported(self):
        """Nodes missing a widget record are reported as failures."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()
        out = StringIO()
        call_command("validate", codes=[IntegrityCheck.NO_WIDGETS.value], stdout=out)
        self.assertIn("FAIL", out.getvalue())

    def test_backfill_creates_widgets_with_correct_datatype(self):
        """Fix action creates a widget record using the datatype's default widget."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()

        call_command(
            "validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=StringIO()
        )

        datatypes_with_widgets = DDataType.objects.filter(
            defaultwidget__isnull=False
        ).select_related("defaultwidget")
        for dt in datatypes_with_widgets:
            node = Node.objects.filter(
                nodegroup=self.nodegroup_1, datatype=dt.pk, source_identifier=None
            ).first()
            if node is None:
                continue
            widget = CardXNodeXWidget.objects.filter(node=node, card=card).first()
            self.assertIsNotNone(
                widget, f"No widget created for node with datatype {dt.pk}"
            )
            self.assertEqual(widget.widget_id, dt.defaultwidget_id)

    def test_backfill_sortorder_sequential_from_zero(self):
        """When a card has no existing widgets, backfilled widgets get
        consecutive sortorders starting at 0."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()

        call_command(
            "validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=StringIO()
        )

        sortorders = sorted(
            CardXNodeXWidget.objects.filter(card=card).values_list(
                "sortorder", flat=True
            )
        )
        self.assertFalse(
            any(s is None for s in sortorders), "NULL sortorder after backfill"
        )
        self.assertEqual(sortorders, list(range(len(sortorders))))

    def test_backfill_sortorder_continues_after_existing(self):
        """When a card already has widgets with explicit sortorders, backfilled
        widgets are appended after the current maximum."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        existing = list(CardXNodeXWidget.objects.filter(card=card))
        for i, widget in enumerate(existing):
            widget.sortorder = i
        CardXNodeXWidget.objects.bulk_update(existing, ["sortorder"])

        # Delete the last widget to create a gap to fill.
        deleted = existing[-1]
        deleted_node = deleted.node
        deleted.delete()
        expected_sortorder = len(existing) - 1  # max remaining + 1

        call_command(
            "validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=StringIO()
        )

        new_widget = CardXNodeXWidget.objects.get(node=deleted_node, card=card)
        self.assertEqual(new_widget.sortorder, expected_sortorder)

    def test_backfill_suggests_reexport_without_export_flag(self):
        """Without --export, the fix outputs a message suggesting manual re-export."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()
        out = StringIO()
        call_command("validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=out)
        self.assertIn("modified in the database only", out.getvalue())
        self.assertIn("datatype_lookups", out.getvalue())

    def test_backfill_export_runs_regardless_of_verbosity(self):
        """Export suggestion appears even at --verbosity=0."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()
        out = StringIO()
        call_command(
            "validate",
            fix=[IntegrityCheck.NO_WIDGETS.value],
            verbosity=0,
            stdout=out,
        )
        self.assertIn("modified in the database only", out.getvalue())

    def test_backfill_export_flag_triggers_export(self):
        """With --export, packages export_graphs is invoked for the modified graph."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()
        with patch("arches.management.commands.validate.call_command") as mock_cc:
            call_command(
                "validate",
                fix=[IntegrityCheck.NO_WIDGETS.value],
                export=True,
                export_dir=".",
                stdout=StringIO(),
            )
        packages_calls = [
            c for c in mock_cc.call_args_list if c.args and c.args[0] == "packages"
        ]
        self.assertEqual(len(packages_calls), 1)
        self.assertEqual(packages_calls[0].kwargs["operation"], "export_graphs")

    def test_backfill_report_passes_after_fix(self):
        """The post-fix report reflects the repaired state."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()
        out = StringIO()
        call_command("validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=out)
        self.assertIn("PASS", out.getvalue())
        self.assertNotIn("FAIL", out.getvalue())

    def test_backfill_skips_graphs_with_drafts(self):
        """Graphs with a draft are not backfilled, since promoting the draft
        would discard the change."""
        GraphModel.objects.create(
            name="Datatype Lookups draft",
            isresource=True,
            source_identifier_id=self.graph.pk,
        )
        source_node = Node.objects.get(nodegroup=self.nodegroup_1, datatype="string")
        CardXNodeXWidget.objects.filter(node=source_node).delete()
        out = StringIO()

        call_command("validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=out)

        self.assertFalse(CardXNodeXWidget.objects.filter(node=source_node).exists())
        self.assertIn("graph has a draft", out.getvalue())
        self.assertIn("FAIL", out.getvalue())

    def test_backfill_does_not_publish_unpublished_graph(self):
        GraphModel.objects.filter(pk=self.graph.pk).update(publication=None)
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()

        call_command(
            "validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=StringIO()
        )

        self.assertIsNone(GraphModel.objects.get(pk=self.graph.pk).publication_id)

    def test_backfill_updates_existing_publication(self):
        Graph.objects.get(pk=self.graph.pk).publish()
        before = GraphModel.objects.get(pk=self.graph.pk).publication_id
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        CardXNodeXWidget.objects.filter(card=card).delete()

        call_command(
            "validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=StringIO()
        )

        graph = GraphModel.objects.get(pk=self.graph.pk)
        self.assertEqual(graph.publication_id, before)
        published_graph = graph.publication.publishedgraph_set.first()
        published_widget_ids = {
            widget["id"]
            for widget in published_graph.serialized_graph["cards_x_nodes_x_widgets"]
        }
        for widget in CardXNodeXWidget.objects.filter(card=card):
            self.assertIn(str(widget.pk), published_widget_ids)

    def test_backfill_does_not_overwrite_existing_widget(self):
        widget = CardXNodeXWidget.objects.get(
            node__nodegroup=self.nodegroup_1, node__datatype="string"
        )
        widget.sortorder = 99
        widget.label = "custom"
        widget.save()

        changes, skipped = backfill_missing_widgets(
            Node.objects.filter(pk=widget.node_id)
        )

        widget.refresh_from_db()
        self.assertEqual(widget.sortorder, 99)
        self.assertEqual(str(widget.label), "custom")
        self.assertEqual(changes, {})
        self.assertEqual(skipped, [])

    def test_backfill_reports_unfixable_nodes(self):
        """Nodes without a card can't be backfilled and are not reported as fixed."""
        CardModel.objects.filter(graph=self.graph, nodegroup=self.nodegroup_1).delete()
        out = StringIO()
        call_command("validate", fix=[IntegrityCheck.NO_WIDGETS.value], stdout=out)
        self.assertIn("Could not backfill", out.getvalue())
        self.assertIn("FAIL", out.getvalue())

    # --- 1018: NULL_OR_DUPLICATE_CARD_SORTORDER ---

    def test_card_sortorder_pass(self):
        """Cards with unique non-null sortorders do not trigger the check."""
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_CARD_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("PASS", out.getvalue())

    def test_null_card_sortorder_reported(self):
        """A card with a NULL sortorder is reported as a failure."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        card.sortorder = None
        card.save()
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_CARD_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("FAIL", out.getvalue())

    def test_duplicate_card_sortorder_reported(self):
        """Two sibling cards sharing the same sortorder are reported."""
        cards = list(CardModel.objects.filter(graph=self.graph, source_identifier=None))
        for card in cards:
            card.sortorder = 0
        CardModel.objects.bulk_update(cards, ["sortorder"])
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_CARD_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("FAIL", out.getvalue())

    def test_fix_card_sortorders_assigns_sequential_values(self):
        """Fix action assigns consecutive non-null sortorders within each sibling group."""
        cards = list(CardModel.objects.filter(graph=self.graph, source_identifier=None))
        for card in cards:
            card.sortorder = None
        CardModel.objects.bulk_update(cards, ["sortorder"])

        call_command(
            "validate",
            fix=[IntegrityCheck.NULL_OR_DUPLICATE_CARD_SORTORDER.value],
            stdout=StringIO(),
        )

        sortorders = sorted(
            CardModel.objects.filter(
                graph=self.graph, source_identifier=None
            ).values_list("sortorder", flat=True)
        )
        self.assertFalse(any(s is None for s in sortorders), "NULL sortorder after fix")
        self.assertEqual(sortorders, list(range(len(sortorders))))

    def test_fix_card_sortorders_preserves_relative_order(self):
        """Fix places null-sortorder cards before cards with an explicit sortorder,
        matching graph serialization's sort key of (sortorder or 0, cardid)."""
        cards = list(
            CardModel.objects.filter(
                graph=self.graph, source_identifier=None
            ).order_by("cardid")
        )
        self.assertGreaterEqual(len(cards), 2)
        cards[0].sortorder = 10
        cards[1].sortorder = 20
        CardModel.objects.bulk_update(cards[:2], ["sortorder"])

        # Nullify the second card to introduce a problem. After the fix it
        # should move to the front (null → key (0, cardid) < key (10, cardid)),
        # confirming the order actually changed.
        cards[1].sortorder = None
        cards[1].save()

        call_command(
            "validate",
            fix=[IntegrityCheck.NULL_OR_DUPLICATE_CARD_SORTORDER.value],
            stdout=StringIO(),
        )

        card_0 = CardModel.objects.get(pk=cards[0].pk)
        card_1 = CardModel.objects.get(pk=cards[1].pk)
        # null → key (0, cardid) sorts before sortorder=10 → key (10, cardid)
        self.assertEqual(card_1.sortorder, 0)
        self.assertEqual(card_0.sortorder, 1)

    # --- 1021: NULL_OR_DUPLICATE_WIDGET_SORTORDER ---

    def test_widget_sortorder_pass(self):
        """Widgets with unique non-null sortorders per card do not trigger the check."""
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_WIDGET_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("PASS", out.getvalue())

    def test_null_widget_sortorder_reported(self):
        """A widget with a NULL sortorder is reported as a failure."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        widget = CardXNodeXWidget.objects.filter(card=card).first()
        widget.sortorder = None
        widget.save()
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_WIDGET_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("FAIL", out.getvalue())

    def test_duplicate_widget_sortorder_reported(self):
        """Two widgets in the same card sharing a sortorder are reported."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        widgets = list(CardXNodeXWidget.objects.filter(card=card))
        for widget in widgets:
            widget.sortorder = 0
        CardXNodeXWidget.objects.bulk_update(widgets, ["sortorder"])
        out = StringIO()
        call_command(
            "validate",
            codes=[IntegrityCheck.NULL_OR_DUPLICATE_WIDGET_SORTORDER.value],
            stdout=out,
        )
        self.assertIn("FAIL", out.getvalue())

    def test_fix_widget_sortorders_assigns_sequential_values(self):
        """Fix action assigns consecutive non-null sortorders within each card."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        widgets = list(CardXNodeXWidget.objects.filter(card=card))
        for widget in widgets:
            widget.sortorder = None
        CardXNodeXWidget.objects.bulk_update(widgets, ["sortorder"])

        call_command(
            "validate",
            fix=[IntegrityCheck.NULL_OR_DUPLICATE_WIDGET_SORTORDER.value],
            stdout=StringIO(),
        )

        sortorders = sorted(
            CardXNodeXWidget.objects.filter(card=card).values_list(
                "sortorder", flat=True
            )
        )
        self.assertFalse(any(s is None for s in sortorders), "NULL sortorder after fix")
        self.assertEqual(sortorders, list(range(len(sortorders))))

    def test_fix_widget_sortorders_preserves_relative_order(self):
        """Fix places null-sortorder widgets before widgets with an explicit sortorder,
        matching graph serialization's sort key of (sortorder or 0, pk)."""
        card = CardModel.objects.get(graph=self.graph, nodegroup=self.nodegroup_1)
        widgets = list(CardXNodeXWidget.objects.filter(card=card))
        self.assertGreaterEqual(len(widgets), 2)

        # Set all widgets to null, then give the last one a large explicit sortorder.
        for w in widgets:
            w.sortorder = None
        CardXNodeXWidget.objects.bulk_update(widgets, ["sortorder"])
        pivot = widgets[-1]
        pivot.sortorder = 999
        pivot.save()

        call_command(
            "validate",
            fix=[IntegrityCheck.NULL_OR_DUPLICATE_WIDGET_SORTORDER.value],
            stdout=StringIO(),
        )

        pivot.refresh_from_db()
        # pivot had sortorder=999; all others null → key (0, pk). pivot sorts last.
        self.assertEqual(pivot.sortorder, len(widgets) - 1)
        others = CardXNodeXWidget.objects.filter(card=card).exclude(pk=pivot.pk)
        other_sortorders = sorted(others.values_list("sortorder", flat=True))
        self.assertEqual(other_sortorders, list(range(len(widgets) - 1)))
