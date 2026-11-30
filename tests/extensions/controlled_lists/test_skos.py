import uuid

from django.test import TestCase
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import SKOS, DCTERMS, RDF

from arches.app.models.models import DValueType
from arches.extensions.controlled_lists.models import List, ListItem, ListItemValue
from arches.extensions.controlled_lists.utils.skos import (
    SKOSReader,
    SKOSWriter,
    ARCHES,
    ARCHES_CONTROLLED_LISTS,
    is_sortorder_predicate,
)

# these tests can be run from the command line via
# python manage.py test tests.extensions.controlled_lists.test_skos --settings="tests.test_settings"

SCHEME_URI = URIRef("http://example.com/scheme/test-scheme")
CONCEPT_URI = URIRef("http://example.com/concept/test-concept")
CONCEPT2_URI = URIRef("http://example.com/concept/test-concept-2")


def _build_simple_graph():
    """Minimal SKOS graph: one ConceptScheme and one Concept with a prefLabel."""
    g = Graph()
    g.add((SCHEME_URI, RDF.type, SKOS.ConceptScheme))
    g.add((SCHEME_URI, DCTERMS.title, Literal("Test List")))
    g.add((CONCEPT_URI, RDF.type, SKOS.Concept))
    g.add((CONCEPT_URI, SKOS.inScheme, SCHEME_URI))
    g.add((CONCEPT_URI, SKOS.prefLabel, Literal("Test Concept", lang="en")))
    return g


class IsSortorderPredicateTests(TestCase):
    def test_accepts_slash_sortorder(self):
        self.assertTrue(
            is_sortorder_predicate(URIRef("http://example.com/ns/sortorder"))
        )

    def test_accepts_hash_sortorder(self):
        self.assertTrue(
            is_sortorder_predicate(URIRef("http://example.com/ns#sortorder"))
        )

    def test_rejects_unrelated_predicate(self):
        self.assertFalse(is_sortorder_predicate(SKOS.prefLabel))

    def test_rejects_partial_match(self):
        self.assertFalse(
            is_sortorder_predicate(URIRef("http://example.com/sortorders"))
        )


class GenerateUuidv5Tests(TestCase):
    def setUp(self):
        self.reader = SKOSReader()
        self.baseuuid = uuid.uuid4()

    def test_uuid_in_uri_is_extracted(self):
        concept_id = uuid.uuid4()
        uri = URIRef(f"http://example.com/concept/{concept_id}")
        result = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        self.assertEqual(result, concept_id)

    def test_uri_without_uuid_generates_uuid5(self):
        uri = URIRef("http://example.com/no-uuid-here")
        result = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        self.assertEqual(result, uuid.uuid5(self.baseuuid, str(uri)))

    def test_different_baseuuids_produce_different_results(self):
        uri = URIRef("http://example.com/no-uuid")
        result1 = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        result2 = self.reader.generate_uuidv5_from_subject(uuid.uuid4(), uri)
        self.assertNotEqual(result1, result2)

    def test_same_inputs_produce_same_result(self):
        uri = URIRef("http://example.com/no-uuid")
        result1 = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        result2 = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        self.assertEqual(result1, result2)

    def test_returns_uuid_type(self):
        uri = URIRef("http://example.com/no-uuid")
        result = self.reader.generate_uuidv5_from_subject(self.baseuuid, uri)
        self.assertIsInstance(result, uuid.UUID)


class SaveControlledListsBasicTests(TestCase):
    def test_non_graph_input_does_nothing(self):
        SKOSReader().save_controlled_lists_from_skos("not a graph")
        self.assertEqual(List.objects.count(), 0)

    def test_creates_list_from_concept_scheme(self):
        SKOSReader().save_controlled_lists_from_skos(_build_simple_graph())
        self.assertEqual(List.objects.filter(name="Test List").count(), 1)

    def test_creates_list_item_from_concept(self):
        SKOSReader().save_controlled_lists_from_skos(_build_simple_graph())
        lst = List.objects.get(name="Test List")
        self.assertEqual(lst.list_items.count(), 1)

    def test_creates_pref_label_value(self):
        SKOSReader().save_controlled_lists_from_skos(_build_simple_graph())
        lst = List.objects.get(name="Test List")
        item = lst.list_items.first()
        value = item.list_item_values.get(valuetype_id="prefLabel")
        self.assertEqual(value.value, "Test Concept")
        self.assertEqual(value.language_id, "en")

    def test_searchable_attribute_stored_on_list(self):
        g = Graph()
        g.add((SCHEME_URI, RDF.type, SKOS.ConceptScheme))
        g.add((SCHEME_URI, DCTERMS.title, Literal("Searchable List")))
        g.add((SCHEME_URI, ARCHES_CONTROLLED_LISTS.searchable, Literal(True)))
        SKOSReader().save_controlled_lists_from_skos(g)
        self.assertTrue(List.objects.get(name="Searchable List").searchable)

    def test_dcterms_identifier_overrides_fallback_uri(self):
        g = _build_simple_graph()
        g.add(
            (
                CONCEPT_URI,
                DCTERMS.identifier,
                Literal("http://vocab.getty.edu/aat/300047196"),
            )
        )
        SKOSReader().save_controlled_lists_from_skos(g)
        item = List.objects.get(name="Test List").list_items.first()
        self.assertEqual(item.uri, "http://vocab.getty.edu/aat/300047196")

    def test_fallback_uri_is_rdf_about_when_no_identifier(self):
        SKOSReader().save_controlled_lists_from_skos(_build_simple_graph())
        item = List.objects.get(name="Test List").list_items.first()
        self.assertEqual(item.uri, str(CONCEPT_URI))

    def test_sortorder_set_from_arches_controlled_lists_namespace(self):
        # Sortorder values from SKOS are used as sort keys then normalized to
        # 0, 1, 2 ... To prove the predicate is recognised, two sibling items
        # are given sortorders that contradict alphabetical order: "Zebra" gets
        # sortorder=1 and "Apple" gets sortorder=2.  Without the SKOS sortorder
        # alphabetical sorting would place "Apple" first; with it, "Zebra" wins.
        g = Graph()
        g.add((SCHEME_URI, RDF.type, SKOS.ConceptScheme))
        g.add((SCHEME_URI, DCTERMS.title, Literal("Sortorder Test")))
        g.add((CONCEPT_URI, RDF.type, SKOS.Concept))
        g.add((CONCEPT_URI, SKOS.inScheme, SCHEME_URI))
        g.add((CONCEPT_URI, SKOS.prefLabel, Literal("Zebra", lang="en")))
        g.add((CONCEPT_URI, ARCHES_CONTROLLED_LISTS.sortorder, Literal(1)))
        g.add((CONCEPT2_URI, RDF.type, SKOS.Concept))
        g.add((CONCEPT2_URI, SKOS.inScheme, SCHEME_URI))
        g.add((CONCEPT2_URI, SKOS.prefLabel, Literal("Apple", lang="en")))
        g.add((CONCEPT2_URI, ARCHES_CONTROLLED_LISTS.sortorder, Literal(2)))
        SKOSReader().save_controlled_lists_from_skos(g)
        lst = List.objects.get(name="Sortorder Test")
        zebra = lst.list_items.get(list_item_values__value="Zebra")
        apple = lst.list_items.get(list_item_values__value="Apple")
        self.assertLess(zebra.sortorder, apple.sortorder)

    def test_scope_note_creates_list_item_value(self):
        g = _build_simple_graph()
        g.add((CONCEPT_URI, SKOS.scopeNote, Literal("A note.", lang="en")))
        SKOSReader().save_controlled_lists_from_skos(g)
        item = List.objects.get(name="Test List").list_items.first()
        note = item.list_item_values.get(valuetype_id="scopeNote")
        self.assertEqual(note.value, "A note.")

    def test_alt_label_creates_list_item_value(self):
        g = _build_simple_graph()
        g.add((CONCEPT_URI, SKOS.altLabel, Literal("Alternate", lang="en")))
        SKOSReader().save_controlled_lists_from_skos(g)
        item = List.objects.get(name="Test List").list_items.first()
        self.assertTrue(item.list_item_values.filter(valuetype_id="altLabel").exists())


class SaveControlledListsHierarchyTests(TestCase):
    def _build_hierarchy_graph(self):
        g = Graph()
        g.add((SCHEME_URI, RDF.type, SKOS.ConceptScheme))
        g.add((SCHEME_URI, DCTERMS.title, Literal("Hierarchy Test")))
        g.add((CONCEPT_URI, RDF.type, SKOS.Concept))
        g.add((CONCEPT_URI, SKOS.inScheme, SCHEME_URI))
        g.add((CONCEPT_URI, SKOS.prefLabel, Literal("Parent Concept", lang="en")))
        g.add((CONCEPT2_URI, RDF.type, SKOS.Concept))
        g.add((CONCEPT2_URI, SKOS.inScheme, SCHEME_URI))
        g.add((CONCEPT2_URI, SKOS.prefLabel, Literal("Child Concept", lang="en")))
        return g

    def test_broader_sets_parent_relationship(self):
        g = self._build_hierarchy_graph()
        g.add((CONCEPT2_URI, SKOS.broader, CONCEPT_URI))
        SKOSReader().save_controlled_lists_from_skos(g)
        lst = List.objects.get(name="Hierarchy Test")
        parent = lst.list_items.get(list_item_values__value="Parent Concept")
        child = lst.list_items.get(list_item_values__value="Child Concept")
        self.assertIsNone(parent.parent_id)
        self.assertEqual(child.parent_id, parent.pk)

    def test_narrower_sets_parent_relationship(self):
        g = self._build_hierarchy_graph()
        g.add((CONCEPT_URI, SKOS.narrower, CONCEPT2_URI))
        SKOSReader().save_controlled_lists_from_skos(g)
        lst = List.objects.get(name="Hierarchy Test")
        parent = lst.list_items.get(list_item_values__value="Parent Concept")
        child = lst.list_items.get(list_item_values__value="Child Concept")
        self.assertIsNone(parent.parent_id)
        self.assertEqual(child.parent_id, parent.pk)

    def test_root_item_has_no_parent(self):
        g = self._build_hierarchy_graph()
        g.add((CONCEPT2_URI, SKOS.broader, CONCEPT_URI))
        SKOSReader().save_controlled_lists_from_skos(g)
        lst = List.objects.get(name="Hierarchy Test")
        self.assertEqual(lst.list_items.filter(parent__isnull=True).count(), 1)

    def test_sortorder_assigned_after_import(self):
        g = self._build_hierarchy_graph()
        g.add((CONCEPT2_URI, SKOS.broader, CONCEPT_URI))
        SKOSReader().save_controlled_lists_from_skos(g)
        lst = List.objects.get(name="Hierarchy Test")
        for item in lst.list_items.all():
            self.assertIsNotNone(item.sortorder)


class OverwriteOptionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Use a URI with a UUID so the same list ID is deterministically extracted
        cls.list_uuid = uuid.uuid4()
        cls.scheme_uri = URIRef(f"http://example.com/scheme/{cls.list_uuid}")
        # Use bulk_create to avoid ES operations from List.save()
        cls.existing_list = List(id=cls.list_uuid, name="Original Name")
        List.objects.bulk_create([cls.existing_list])

    def _build_graph(self):
        g = Graph()
        g.add((self.scheme_uri, RDF.type, SKOS.ConceptScheme))
        g.add((self.scheme_uri, DCTERMS.title, Literal("Updated Name")))
        return g

    def test_ignore_skips_existing_list(self):
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="ignore"
        )
        self.assertEqual(List.objects.get(id=self.list_uuid).name, "Original Name")

    def test_ignore_does_not_create_duplicate(self):
        initial_count = List.objects.count()
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="ignore"
        )
        self.assertEqual(List.objects.count(), initial_count)

    def test_overwrite_replaces_existing_list(self):
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="overwrite"
        )
        self.assertEqual(List.objects.get(id=self.list_uuid).name, "Updated Name")

    def test_overwrite_does_not_create_extra_list(self):
        initial_count = List.objects.count()
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="overwrite"
        )
        self.assertEqual(List.objects.count(), initial_count)

    def test_duplicate_creates_additional_list(self):
        initial_count = List.objects.count()
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="duplicate"
        )
        self.assertEqual(List.objects.count(), initial_count + 1)

    def test_duplicate_preserves_original_list(self):
        SKOSReader().save_controlled_lists_from_skos(
            self._build_graph(), overwrite_options="duplicate"
        )
        self.assertTrue(List.objects.filter(id=self.list_uuid).exists())


class SKOSWriterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lst = List(name="Writer Test List", searchable=False)
        List.objects.bulk_create([cls.lst])

        cls.parent_item = ListItem(
            list=cls.lst, sortorder=0, uri="http://example.com/item/parent"
        )
        cls.child_item = ListItem(
            list=cls.lst,
            parent=cls.parent_item,
            sortorder=0,
            uri="http://example.com/item/child",
        )
        # Save parent first so FK is set before child references it
        ListItem.objects.bulk_create([cls.parent_item])
        cls.child_item.parent = cls.parent_item
        ListItem.objects.bulk_create([cls.child_item])

        cls.pref_label = ListItemValue(
            list_item=cls.parent_item,
            valuetype=DValueType.objects.get(valuetype="prefLabel"),
            language_id="en",
            value="Parent Label",
        )
        ListItemValue.objects.bulk_create([cls.pref_label])

    def _parse(self, rdf_str):
        g = Graph()
        g.parse(data=rdf_str, format="xml")
        return g

    def test_generates_concept_scheme_for_list(self):
        rdf_str = SKOSWriter().write_controlled_lists([self.lst], [], format="xml")
        g = self._parse(rdf_str)
        schemes = list(g.subjects(RDF.type, SKOS.ConceptScheme))
        self.assertEqual(len(schemes), 1)

    def test_list_name_written_as_dcterms_title(self):
        rdf_str = SKOSWriter().write_controlled_lists([self.lst], [], format="xml")
        g = self._parse(rdf_str)
        schemes = list(g.subjects(RDF.type, SKOS.ConceptScheme))
        titles = list(g.objects(schemes[0], DCTERMS.title))
        self.assertEqual(str(titles[0]), "Writer Test List")

    def test_searchable_false_written_to_graph(self):
        rdf_str = SKOSWriter().write_controlled_lists([self.lst], [], format="xml")
        g = self._parse(rdf_str)
        schemes = list(g.subjects(RDF.type, SKOS.ConceptScheme))
        vals = list(g.objects(schemes[0], ARCHES_CONTROLLED_LISTS.searchable))
        self.assertEqual(len(vals), 1)
        self.assertFalse(vals[0].toPython())

    def test_searchable_true_written_to_graph(self):
        searchable_lst = List(name="Searchable", searchable=True)
        List.objects.bulk_create([searchable_lst])
        rdf_str = SKOSWriter().write_controlled_lists(
            [searchable_lst], [], format="xml"
        )
        g = self._parse(rdf_str)
        schemes = list(g.subjects(RDF.type, SKOS.ConceptScheme))
        vals = list(g.objects(schemes[0], ARCHES_CONTROLLED_LISTS.searchable))
        self.assertTrue(vals[0].toPython())

    def test_generates_concept_for_each_list_item(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item, self.child_item], format="xml"
        )
        g = self._parse(rdf_str)
        concepts = list(g.subjects(RDF.type, SKOS.Concept))
        self.assertEqual(len(concepts), 2)

    def test_list_item_uri_written_as_dcterms_identifier(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item], format="xml"
        )
        g = self._parse(rdf_str)
        parent_node = ARCHES[str(self.parent_item.id)]
        identifiers = list(g.objects(parent_node, DCTERMS.identifier))
        self.assertEqual(len(identifiers), 1)
        self.assertEqual(str(identifiers[0]), self.parent_item.uri)

    def test_list_item_linked_to_scheme_via_in_scheme(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item], format="xml"
        )
        g = self._parse(rdf_str)
        parent_node = ARCHES[str(self.parent_item.id)]
        in_scheme = list(g.objects(parent_node, SKOS.inScheme))
        self.assertEqual(len(in_scheme), 1)
        self.assertEqual(in_scheme[0], ARCHES[str(self.lst.id)])

    def test_child_item_has_broader_relationship(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item, self.child_item], format="xml"
        )
        g = self._parse(rdf_str)
        child_node = ARCHES[str(self.child_item.id)]
        parent_node = ARCHES[str(self.parent_item.id)]
        self.assertIn((child_node, SKOS.broader, parent_node), g)

    def test_parent_item_has_narrower_relationship(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item, self.child_item], format="xml"
        )
        g = self._parse(rdf_str)
        parent_node = ARCHES[str(self.parent_item.id)]
        child_node = ARCHES[str(self.child_item.id)]
        self.assertIn((parent_node, SKOS.narrower, child_node), g)

    def test_sortorder_written_to_graph(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item], format="xml"
        )
        g = self._parse(rdf_str)
        parent_node = ARCHES[str(self.parent_item.id)]
        sortorder_vals = list(g.objects(parent_node, ARCHES_CONTROLLED_LISTS.sortorder))
        self.assertEqual(len(sortorder_vals), 1)
        self.assertEqual(int(sortorder_vals[0]), self.parent_item.sortorder)

    def test_pref_label_written_with_language(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item], format="xml"
        )
        g = self._parse(rdf_str)
        pref_labels = list(g.triples((None, SKOS.prefLabel, None)))
        self.assertEqual(len(pref_labels), 1)
        label_literal = pref_labels[0][2]
        self.assertEqual(str(label_literal), "Parent Label")
        self.assertEqual(label_literal.language, "en")

    def test_no_broader_for_root_item(self):
        rdf_str = SKOSWriter().write_controlled_lists(
            [self.lst], [self.parent_item], format="xml"
        )
        g = self._parse(rdf_str)
        broader_triples = list(g.triples((None, SKOS.broader, None)))
        self.assertEqual(len(broader_triples), 0)

    def test_empty_inputs_produce_valid_rdf(self):
        rdf_str = SKOSWriter().write_controlled_lists([], [], format="xml")
        g = self._parse(rdf_str)
        self.assertIsNotNone(g)
