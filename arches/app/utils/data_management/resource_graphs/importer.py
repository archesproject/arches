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

import logging
import uuid
from arches.app.models.graph import Graph
from arches.app.models.models import (
    CardXNodeXWidget,
    DDataType,
    Widget,
    ReportTemplate,
    Ontology,
    OntologyClass,
    GraphXPublishedGraph,
    Language,
    Node,
    PublishedGraph,
    Resource2ResourceConstraint,
)
from arches.app.utils.betterJSONSerializer import JSONSerializer, JSONDeserializer
from arches.app.models.models import GraphXMapping
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _
from arches.app.models.system_settings import settings

logger = logging.getLogger(__name__)


class GraphImportReporter:
    def __init__(self, graphs):
        self.name = ""
        self.resource_model = False
        self.graphs = len(graphs)
        self.graphs_saved = 0
        self.graph_id = ""

    def update_graphs_saved(self, count=1):
        self.graphs_saved += count

    def report_results(self):
        if self.resource_model is True:
            result = "Saved Resource Model: {0}"
        else:
            result = "Saved Branch: {0}"

        print(result.format(self.name))


class GraphImportException(Exception):
    pass


def clear_missing_branch_publications(graphids):
    """
    Clears node links to source branch publications that don't exist.
    Run after every graph in a batch is imported, as a node may reference the
    publication of a graph imported later in the same batch.
    """
    missing_links = Node.objects.filter(
        graph_id__in=graphids, sourcebranchpublication_id__isnull=False
    ).exclude(
        sourcebranchpublication_id__in=GraphXPublishedGraph.objects.values(
            "publicationid"
        )
    )
    missing = set(missing_links.values_list("graph_id", "sourcebranchpublication_id"))
    if not missing:
        return

    for graphid, publicationid in missing:
        logger.warning(
            "Source branch publication {0} not found; clearing branch link on nodes in graph {1}".format(
                publicationid, graphid
            )
        )
    cleared = missing_links.update(sourcebranchpublication=None)
    print(
        "Cleared {0} link(s) to missing source branch publications in {1} graph(s)".format(
            cleared, len({graphid for graphid, _ in missing})
        )
    )

    missing_publication_ids = {str(publicationid) for _, publicationid in missing}
    for published_graph in PublishedGraph.objects.filter(
        publication__graph_id__in={graphid for graphid, _ in missing}
    ):
        serialized_nodes = (published_graph.serialized_graph or {}).get("nodes", [])
        for node in serialized_nodes:
            if str(node.get("sourcebranchpublication_id")) in missing_publication_ids:
                node["sourcebranchpublication_id"] = None
        published_graph.save()


def import_graph(
    graphs, overwrite_graphs=True, user=None, clear_missing_branch_links=False
):
    reporter = GraphImportReporter(graphs)

    def update_resource_instance_config(node):
        if node.datatype not in ("resource-instance", "resource-instance-list"):
            return
        if not isinstance(node.config, dict):
            return

        for graph_config in node.config.get("graphs") or []:
            if "relationshipSource" in graph_config:
                continue

            use_ontology = graph_config.pop("useOntologyRelationship", None)
            ontology_property = graph_config.pop("ontologyProperty", None)
            inverse_ontology_property = graph_config.pop(
                "inverseOntologyProperty", None
            )
            relationship_concept = graph_config.pop("relationshipConcept", None)
            inverse_relationship_concept = graph_config.pop(
                "inverseRelationshipConcept", None
            )

            if use_ontology is None:
                # configs without the flag only ever set the ontology properties
                use_ontology = (
                    ontology_property is not None
                    or inverse_ontology_property is not None
                ) and (
                    relationship_concept is None
                    and inverse_relationship_concept is None
                )

            if use_ontology:
                relationship_source = "ontology"
                relationship = ontology_property
                inverse_relationship = inverse_ontology_property
            else:
                relationship_source = "concept"
                relationship = relationship_concept
                inverse_relationship = inverse_relationship_concept
                value = relationship or inverse_relationship
                if value:
                    try:
                        uuid.UUID(str(value))
                    except ValueError:
                        relationship_source = "reference"

            graph_config["relationshipSource"] = relationship_source
            graph_config["relationship"] = relationship
            graph_config["inverseRelationship"] = inverse_relationship

    def check_default_configs(default_configs, configs):
        if default_configs is not None:
            if configs is None:
                configs = {}
            else:
                try:
                    "" in configs  # Checking if configs is a dict-like object
                except AttributeError:
                    configs = JSONDeserializer().deserialize(configs)
            for default_key in default_configs:
                if default_key not in configs:
                    configs[default_key] = default_configs[default_key]
        return configs

    with transaction.atomic():
        errors = []
        for resource in graphs:
            if len(list(OntologyClass.objects.all())) > 0:
                if resource["ontology_id"] is not None and resource[
                    "ontology_id"
                ] not in [
                    str(f["ontologyid"])
                    for f in Ontology.objects.all().values("ontologyid")
                ]:
                    errors.append(
                        _(
                            "The ontologyid of the graph you're trying to load does not exist in Arches."
                        )
                    )
            else:
                logger.warning(
                    "No ontologies have been loaded. Any GraphModel that depends on an ontology cannot be loaded."
                )

            reporter.name = resource["name"]
            reporter.resource_model = resource["isresource"]
            reporter.graph_id = resource["graphid"]

            publication_data = resource.get("publication")
            if publication_data:
                del resource["publication"]

            try:
                graph = Graph(resource)
                graph.slugify_node_aliases()

                ontology_classes = [
                    str(f["source"])
                    for f in OntologyClass.objects.all().values("source")
                ]

                for node in list(graph.nodes.values()):
                    if resource["ontology_id"] is not None:
                        if node.ontologyclass not in ontology_classes:
                            errors.append(
                                _(
                                    "The ontology class of this node does not exist in the indicated ontology scheme."
                                )
                            )

                    # 8.x & 8.2 Compatibility. Allow 8.1 configured resource instance nodes.
                    # TODO Remove in V9.0
                    update_resource_instance_config(node)

                    node_config = node.config

                    default_config = DDataType.objects.get(
                        datatype=node.datatype
                    ).defaultconfig
                    node.config = check_default_configs(default_config, node_config)

                if not hasattr(graph, "cards"):
                    errors.append("{0} graph has no attribute cards".format(graph.name))
                else:
                    if (
                        len(Graph.objects.filter(pk=graph.graphid)) == 0
                        or overwrite_graphs is True
                    ):
                        if hasattr(graph, "reports"):
                            for report in graph.reports:
                                if report["active"]:
                                    report_config = report["config"]
                                    default_config = ReportTemplate.objects.get(
                                        templateid=report["template_id"]
                                    ).defaultconfig
                                    graph.config = check_default_configs(
                                        default_config, report_config
                                    )
                                    graph.template_id = report["template_id"]
                        graph.save()
                        reporter.update_graphs_saved()
                    else:
                        overwrite_input = input(
                            _("Overwrite {0} (Y/N) ? ").format(graph.name)
                        )
                        if overwrite_input.lower() in ("t", "true", "y", "yes"):
                            graph.save()
                        else:
                            raise GraphImportException(
                                _("{0} - already exists. Skipping import.").format(
                                    graph.name
                                )
                            )

                # nodegroups must exist before permissions can reference them
                graph.update_permissions_from_serialized_graph(resource)

                if not hasattr(graph, "cards_x_nodes_x_widgets"):
                    errors.append(
                        "{0} graph has no attribute cards_x_nodes_x_widgets".format(
                            graph.name
                        )
                    )
                else:
                    for card_x_node_x_widget in graph.cards_x_nodes_x_widgets:
                        card_x_node_x_widget_config = card_x_node_x_widget["config"]
                        default_config = Widget.objects.get(
                            widgetid=card_x_node_x_widget["widget_id"]
                        ).defaultconfig
                        card_x_node_x_widget["config"] = check_default_configs(
                            default_config, card_x_node_x_widget_config
                        )
                        CardXNodeXWidget.objects.update_or_create(
                            # Only check the combination of unique fields.
                            # Comparing the entire object against the database
                            # may fail because the incoming json may differ
                            # slightly from the database representation, e.g.
                            # 'placeholder': 'Enter text'
                            # -> 'placeholder': {'en': 'Enter text'} in db
                            card_id=card_x_node_x_widget["card_id"],
                            node_id=card_x_node_x_widget["node_id"],
                            widget_id=card_x_node_x_widget["widget_id"],
                            defaults=card_x_node_x_widget,
                        )

                with transaction.atomic():
                    # saves graph publication with serialized graph
                    graph = Graph.objects.select_related("ontology").get(
                        pk=graph.graphid, source_identifier_id__isnull=True
                    )  # retrieve graph using the ORM to ensure strings are I18n_Strings

                    if publication_data:
                        GraphXPublishedGraph.objects.update_or_create(
                            publicationid=publication_data["publicationid"],
                            defaults={
                                "notes": publication_data.get("notes"),
                                "graph_id": publication_data.get("graph_id"),
                                "user_id": user.id if user else None,
                                "published_time": publication_data.get(
                                    "published_time"
                                ),
                            },
                        )

                        graph.publication_id = publication_data["publicationid"]
                        graph.has_unpublished_changes = False

                        Graph.objects.filter(pk=graph.pk).update(
                            has_unpublished_changes=graph.has_unpublished_changes,
                            publication_id=graph.publication_id,
                        )

                        for language_tuple in settings.LANGUAGES:
                            language = Language.objects.get(code=language_tuple[0])

                            translation.activate(language=language_tuple[0])

                            PublishedGraph.objects.update_or_create(
                                publication_id=publication_data["publicationid"],
                                language=language,
                                defaults={
                                    "serialized_graph": JSONDeserializer().deserialize(
                                        JSONSerializer().serialize(
                                            graph, force_recalculation=True
                                        )
                                    )
                                },
                            )

                        translation.deactivate()
                    else:
                        graph.publish()

            except GraphImportException as ge:
                logger.exception(ge)
                errors.append(ge)
            except Exception as e:
                errors.append(str(e))
                logger.exception(e)
            # try/except block here until all graphs have a resource_2_resource_constraints object.
            try:
                if not hasattr(graph, "resource_2_resource_constraints"):
                    errors.append(
                        "{0} graph has no attribute resource_2_resource_constraints".format(
                            graph.resource_2_resource_constraints
                        )
                    )
                else:
                    for (
                        resource_2_resource_constraint
                    ) in graph.resource_2_resource_constraints:
                        resource2resourceconstraint = (
                            Resource2ResourceConstraint.objects.update_or_create(
                                **resource_2_resource_constraint
                            )
                        )
            except:
                pass

        if clear_missing_branch_links:
            clear_missing_branch_publications(
                [resource["graphid"] for resource in graphs]
            )

        return errors, reporter


def import_mapping_file(mapping_file):
    resource_model_id = mapping_file["resource_model_id"]
    mapping = mapping_file

    GraphXMapping.objects.update_or_create(
        graph_id=uuid.UUID(str(resource_model_id)), mapping=mapping
    )
