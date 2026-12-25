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

import zipfile
import json
import uuid
import logging
from collections import Counter
from dateutil import tz
from http import HTTPStatus
from io import BytesIO

from django.contrib.auth.decorators import permission_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.db.models import F, Func, ProtectedError, Q
from django.urls import reverse
from django.utils.translation import gettext as _, ngettext
from django.utils.decorators import method_decorator
from django.http import HttpResponseNotFound, HttpResponse
from django.views.generic import View, TemplateView
from django.contrib.auth.models import User, Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.cache import caches
from guardian.models import GroupObjectPermission, UserObjectPermission
from django.utils import translation
from django.core.exceptions import PermissionDenied
from arches.app.utils import task_management

from arches.app.utils.betterJSONSerializer import JSONSerializer, JSONDeserializer
from arches.app.utils.response import JSONResponse, JSONErrorResponse
from arches.app.utils.update_resource_instance_data_based_on_graph_diff import (
    resource_instance_data_update_in_progress,
    update_resource_instance_data_based_on_graph_diff,
)
from arches.app.models import models
from arches.app.models.graph import Graph, GraphValidationError
from arches.app.models.card import Card
from arches.app.models.fields.i18n import I18n_String
from arches.app.models.system_settings import settings
from arches.app.utils.data_management.resource_graphs.exporter import (
    get_graphs_for_export,
    create_mapping_configuration_file,
)
from arches.app.utils.data_management.resource_graphs import importer as GraphImporter
from arches.app.utils.system_metadata import system_metadata
from arches.app.views.base import BaseManagerView
from arches.app.utils.permission_backend import (
    assign_perm,
    get_perms,
    remove_perm,
)

logger = logging.getLogger(__name__)


class GraphBaseView(BaseManagerView):
    def get_context_data(self, **kwargs):
        context = super(GraphBaseView, self).get_context_data(**kwargs)
        try:
            context["graphid"] = self.graph.graphid
            context["graph"] = JSONSerializer().serializeToPython(self.graph)
            context["graph_json"] = JSONSerializer().serialize(self.graph)
            context["root_node"] = self.graph.node_set.get(istopnode=True)
        except Exception:
            pass
        return context


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class GraphSettingsView(GraphBaseView):
    def get(self, request, graphid):
        self.graph = models.GraphModel.objects.get(graphid=graphid)

        resource_data = []

        node = models.Node.objects.get(graph_id=graphid, istopnode=True)
        relatable_resources = node.get_relatable_resources()
        resource_graphs = models.GraphModel.objects.filter(Q(isresource=True)).exclude(
            graphid=settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID
        )

        top_nodes = models.Node.objects.filter(
            graph__in=resource_graphs, istopnode=True
        ).select_related("graph")
        for node_model in top_nodes:
            resource_data.append(
                {
                    "id": node_model.nodeid,
                    "graph": node_model.graph,
                    "is_relatable": (node_model in relatable_resources),
                }
            )

        return JSONResponse(
            {
                "icons": JSONSerializer().serializeToPython(
                    models.Icon.objects.order_by("name")
                ),
                "node_count": models.Node.objects.filter(graph=self.graph).count(),
                "resources": JSONSerializer().serializeToPython(resource_data),
            }
        )

    @transaction.atomic
    def post(self, request, graphid):
        graph = Graph.objects.filter(graphid=graphid).select_for_update().get()
        data = JSONDeserializer().deserialize(request.body)

        # update nodegroups
        nodegroup_ids_to_serialized_nodegroups = {}
        for serialized_nodegroup in data["graph"]["nodegroups"]:
            nodegroup_ids_to_serialized_nodegroups[
                serialized_nodegroup["nodegroupid"]
            ] = serialized_nodegroup

        for nodegroup in models.NodeGroup.objects.filter(
            nodegroupid__in=nodegroup_ids_to_serialized_nodegroups.keys()
        ):
            nodegroup.cardinality = nodegroup_ids_to_serialized_nodegroups[
                str(nodegroup.nodegroupid)
            ]["cardinality"]
            nodegroup.save()

        # refresh the graph to ensure nodegroup changes are reflected
        graph.refresh_from_database()

        # update root node
        root_node = models.Node.objects.get(graph_id=graphid, istopnode=True)
        root_node.set_relatable_resources(data.get("relatable_resource_ids"))
        try:
            root_node.datatype = data["graph"]["root"]["datatype"]
        except KeyError as e:
            print(e, "Cannot find root node datatype")
        root_node.ontologyclass = (
            data.get("ontology_class")
            if data.get("graph").get("ontology_id") is not None
            else None
        )
        root_node.name = data["graph"]["root"]["name"]

        if graph.isresource is False and "root" in data["graph"]:
            root_node.config = data["graph"]["root"]["config"]

        root_node.save()

        # update graph metadata
        data_keys = [
            "iconclass",
            "name",
            "author",
            "description",
            "isresource",
            "ontology_id",
            "version",
            "subtitle",
            "color",
            "jsonldcontext",
            "config",
            "template_id",
            "is_copy_immutable",
        ]
        if graph.source_identifier is not None:
            data_keys.append("slug")
        for key, value in data.get("graph").items():
            if key in data_keys:
                setattr(graph, key, value)

        graph.root.name = root_node.name
        if root_node.ontologyclass:
            graph.root.ontologyclass = root_node.ontologyclass

        try:
            graph.save()
        except GraphValidationError as e:
            return JSONErrorResponse(e.title, e.message)

        return JSONResponse(
            {
                "success": True,
                "graph": graph,
                "relatable_resource_ids": [
                    res.nodeid for res in root_node.get_relatable_resources()
                ],
            }
        )


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class GraphManagerView(GraphBaseView):
    def get(self, request, graphid):
        if graphid is None or graphid == "":
            root_nodes = models.Node.objects.filter(istopnode=True)
            context = self.get_context_data(
                main_script="views/graph",
                root_nodes=JSONSerializer().serialize(root_nodes),
            )
            context["graph_models"] = models.GraphModel.objects.all().exclude(
                graphid=settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID
            )
            context["graphs"] = JSONSerializer().serialize(
                context["graph_models"], exclude=["functions"]
            )
            context["nav"]["title"] = _("Arches Designer")
            context["nav"]["icon"] = "fa-bookmark"

            context["nav"]["help"] = {
                "title": _("Using the Arches Designer"),
                "templates": ["arches-designer-help"],
            }
            return render(request, "views/graph.htm", context)


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class GraphDesignerView(GraphBaseView):
    def get_ontology_namespaces(self):
        ontology_namespaces = settings.ONTOLOGY_NAMESPACES
        for ontology in models.Ontology.objects.all():
            try:
                namespace_keys = ontology.namespaces.keys()
                for k in namespace_keys:
                    if k not in ontology_namespaces:
                        ontology_namespaces[k] = ontology.namespaces[k]
            except AttributeError as e:
                logger.info(
                    _(
                        "No namespaces appear to be associated with {ontology.ontologyid} in the ontologies table."
                        " This is not a problem as long as all necessary namespaces are included in the"
                        " ONTOLOGY_NAMESPACES setting."
                    ).format(**locals())
                )
        return ontology_namespaces

    def get(self, request, graphid):
        if graphid == settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID:
            if not request.user.has_perm("models.edit_system_settings"):
                raise PermissionDenied

        self.source_graph = Graph.objects.get(pk=graphid)
        draft_graph = self.source_graph.get_draft_graph()

        if draft_graph:
            self.graph = draft_graph
        else:
            self.graph = self.source_graph

        serialized_graph = JSONDeserializer().deserialize(
            JSONSerializer().serialize(self.graph, force_recalculation=True)
        )
        primary_descriptor_functions = models.FunctionXGraph.objects.filter(
            graph=self.graph
        ).filter(function__functiontype="primarydescriptors")

        datatypes = models.DDataType.objects.select_related("defaultwidget")
        primary_descriptor_function = JSONSerializer().serialize(
            primary_descriptor_functions[0]
            if len(primary_descriptor_functions) > 0
            else None
        )
        widgets = models.Widget.objects.all()
        card_components = models.CardComponent.objects.all()
        graph_models = models.GraphModel.objects.all().exclude(
            graphid=settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID
        )

        branch_graphs = Graph.objects.exclude(pk=graphid).exclude(isresource=True)
        if self.graph.ontology is not None:
            branch_graphs = branch_graphs.filter(ontology=self.graph.ontology)

        context = self.get_context_data(
            main_script="views/graph-designer",
            datatypes_json=JSONSerializer().serialize(
                datatypes, exclude=["modulename", "isgeometric"]
            ),
            datatypes=datatypes,
            ontology_namespaces=self.get_ontology_namespaces(),
            branches=JSONSerializer().serialize(
                branch_graphs,
                exclude=[
                    "cards",
                    "domain_connections",
                    "functions",
                    "cards",
                    "deploymentfile",
                    "deploymentdate",
                ],
                force_recalculation=True,
            ),
            branch_list={
                "title": _("Branch Library"),
                "search_placeholder": _("Find a graph branch"),
            },
            widgets=widgets,
            widgets_json=JSONSerializer().serialize(widgets),
            card_components=card_components,
            card_components_json=JSONSerializer().serialize(card_components),
            cards=JSONSerializer().serialize(serialized_graph["cards"]),
            cardwidgets=JSONSerializer().serialize(
                serialized_graph["cards_x_nodes_x_widgets"]
            ),
            map_layers=models.MapLayer.objects.all(),
            map_markers=models.MapMarker.objects.all(),
            map_sources=models.MapSource.objects.all(),
            applied_functions=JSONSerializer().serialize(serialized_graph["functions"]),
            primary_descriptor_function=primary_descriptor_function,
            report_templates=models.ReportTemplate.objects.all(),
            ontologies=JSONSerializer().serialize(
                models.Ontology.objects.filter(parentontology=None),
                exclude=["version", "path"],
            ),
            ontology_classes=JSONSerializer().serialize(
                models.OntologyClass.objects.values("source", "ontology_id")
            ),
            graph_models=graph_models,
            constraints=JSONSerializer().serialize(
                models.ConstraintModel.objects.filter(
                    card__pk__in=[
                        card_dict["cardid"] for card_dict in serialized_graph["cards"]
                    ]
                )
            ),
        )

        context["graphs"] = JSONSerializer().serialize(
            graph_models, exclude=["functions"]
        )  # returns empty array when called in 'get_context_data'

        context["graph"] = JSONSerializer().serialize(serialized_graph)

        context["nav"]["title"] = self.graph.name

        help_title = _("Designing a Resource Model")
        if not self.graph.isresource:
            help_title = _("Designing a Branch")

        context["publication_resource_instance_count"] = (
            models.ResourceInstance.objects.filter(
                graph_id=self.source_graph.pk,
                graph_publication_id=self.source_graph.publication_id,
            ).count()
        )

        context["source_graph_id"] = self.source_graph.pk

        context["nav"]["menu"] = True
        context["nav"]["help"] = {"title": help_title, "templates": ["graph-tab-help"]}

        return render(request, "views/graph-designer.htm", context)


class GraphDataView(View):
    action = "update_node"

    def get(self, request, graphid, nodeid=None):
        if self.action == "export_graph":
            graph = get_graphs_for_export([graphid])
            graph["metadata"] = system_metadata()
            graph_name = I18n_String(graph["graph"][0]["name"])
            f = JSONSerializer().serialize(graph, indent=4)
            response = HttpResponse(f, content_type="json/plain")
            response["Content-Disposition"] = 'attachment; filename="%s.json"' % (
                graph_name
            )
            return response
        elif self.action == "export_mapping_file":
            files_for_export = create_mapping_configuration_file(graphid, True)
            file_name = Graph.objects.get(graphid=graphid).name

            buffer = BytesIO()

            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip:
                for f in files_for_export:
                    f["outputfile"].seek(0)
                    zip.writestr(f["name"], f["outputfile"].read())

            zip.close()
            buffer.flush()
            zip_stream = buffer.getvalue()
            buffer.close()

            response = HttpResponse()
            response["Content-Disposition"] = (
                "attachment; filename=" + str(file_name) + ".zip"
            )
            response["Content-length"] = str(len(zip_stream))
            response["Content-Type"] = "application/zip"
            response.write(zip_stream)
            return response

        elif self.action == "get_domain_connections":
            res = []
            graph = Graph.objects.get(graphid=graphid)
            ret = graph.get_valid_domain_ontology_classes()
            for r in ret:
                res.append(
                    {
                        "ontology_property": r["ontology_property"],
                        "ontology_classes": [c for c in r["ontology_classes"]],
                    }
                )
            return JSONResponse(res)

        elif self.action == "get_nodes":
            graph = Graph.objects.get(graphid=graphid)
            return JSONResponse(graph.nodes)

        elif self.action == "get_related_nodes":
            parent_nodeid = request.GET.get("parent_nodeid", None)
            graph = Graph.objects.get(graphid=graphid)
            ret = graph.get_valid_ontology_classes(
                nodeid=nodeid, parent_nodeid=parent_nodeid
            )
            return JSONResponse(ret)

        elif self.action == "get_valid_domain_nodes":
            graph = Graph.objects.get(graphid=graphid)
            if nodeid == "":
                nodeid = None
            ret = graph.get_valid_domain_ontology_classes(nodeid=nodeid)
            return JSONResponse(ret)

        return HttpResponseNotFound()

    @method_decorator(permission_required("models.manage_graphs"), name="dispatch")
    def post(self, request, graphid=None):
        ret = {}
        try:
            if self.action == "import_graph":
                graph_file = request.FILES.get("importedGraph").read()
                graphs = JSONDeserializer().deserialize(graph_file)["graph"]
                ret = GraphImporter.import_graph(
                    graphs, user=request.user, clear_missing_branch_links=True
                )
            else:
                if graphid is not None:
                    graph = Graph.objects.get(graphid=graphid)
                data = JSONDeserializer().deserialize(request.body)

                if self.action == "new_graph":
                    is_resource = data["isresource"] if "isresource" in data else False

                    ret = Graph.objects.create_graph(
                        name=(
                            _("New Resource Model") if is_resource else _("New Branch")
                        ),
                        user=request.user,
                        is_resource=is_resource,
                    )

                elif self.action == "update_node":
                    old_node_data = graph.nodes.get(uuid.UUID(data["nodeid"]))

                    if (
                        graph.isresource
                        and old_node_data.datatype != "semantic"
                        and old_node_data.datatype != data["datatype"]
                    ):
                        return JSONErrorResponse(
                            _("Datatype Error"),
                            _(
                                """If you want to change the datatype of an existing node.
                                Delete and then re-create the node, or export the branch then edit the datatype and re-import the branch."""
                            ),
                        )

                    nodegroup_changed = (
                        str(old_node_data.nodegroup_id) != data["nodegroup_id"]
                    )
                    updated_values = graph.update_node(data)
                    if "nodeid" in data and nodegroup_changed is False:
                        if not self.validate_images_only_config(old_node_data, data):
                            return JSONErrorResponse(
                                _("Datatype Error"),
                                _(
                                    "This node cannot be restricted to images only as it holds non-images already."
                                ),
                            )
                        graph.save(nodeid=data["nodeid"])
                    else:
                        graph.save()

                    ret = JSONSerializer().serializeToPython(
                        graph, force_recalculation=True
                    )
                    ret["updated_values"] = updated_values
                    ret["default_card_name"] = graph.temp_node_name

                elif self.action == "update_node_layer":
                    nodeid = uuid.UUID(str(data.get("nodeid")))
                    node = graph.nodes[nodeid]
                    node.config = data["config"]
                    node.save()

                    ret = graph

                elif self.action == "append_branch":
                    graph.append_branch(
                        data["property"],
                        nodeid=data["nodeid"],
                        graphid=data["graphid"],
                        return_appended_graph=True,
                    )
                    graph.save()

                    ret = graph

                elif self.action == "append_node":
                    ret = graph.append_node(nodeid=data["nodeid"])
                    graph.save()

                elif self.action == "move_node":
                    ret = graph.move_node(
                        data["nodeid"], data["property"], data["newparentnodeid"]
                    )
                    graph.save()

                elif self.action == "export_branch":
                    clone_data = graph.copy(root=data)
                    clone_data["copy"].slug = Graph.objects.generate_slug(
                        str(clone_data["copy"].slug) or "exported_branch", False
                    )
                    clone_data["copy"].publication = None
                    clone_data["copy"].save()
                    clone_data["copy"].publish()

                    ret = {"success": True, "graphid": clone_data["copy"].pk}

                elif self.action == "clone_graph":
                    if graph.source_identifier:
                        graph = Graph.objects.get(pk=graph.source_identifier_id)

                    clone_data = graph.copy()
                    ret = clone_data["copy"]
                    ret.slug = Graph.objects.generate_slug(
                        str(clone_data["copy"].slug) or "cloned_model",
                        clone_data["copy"].isresource,
                    )
                    ret.publication = None

                    ret.save()
                    ret.publish()

                elif self.action == "reorder_nodes":
                    json = request.body
                    if json is not None:
                        data = JSONDeserializer().deserialize(json)
                        incoming_node_data = data.get("nodes", [])
                        ordered_node_ids = []
                        graph_ids = set()
                        for json_node in incoming_node_data:
                            ordered_node_ids.append(json_node["nodeid"])
                            graph_ids.add(json_node["graph_id"])
                        if len(graph_ids) != 1:
                            return JSONErrorResponse(
                                _("Error"),
                                _("Nodes must be from the same graph."),
                            )
                        try:
                            graph = Graph.objects.get(graphid=next(iter(graph_ids)))
                        except Graph.DoesNotExist:
                            return JSONErrorResponse(status=HTTPStatus.DoesNotExist)

                        for graph_node_id, graph_node_object in graph.nodes.items():
                            try:
                                idx = ordered_node_ids.index(str(graph_node_id))
                            except ValueError:
                                continue  # might be semantic node
                            graph_node_object.sortorder = idx
                            incoming_node_data[idx]["sortorder"] = idx

                        models.Node.objects.bulk_update(
                            graph.nodes.values(), ["sortorder"]
                        )
                        ret = data

            return JSONResponse(ret, force_recalculation=True)
        except GraphValidationError as e:
            return JSONErrorResponse(e.title, e.message, {"status": "Failed"})

    @method_decorator(permission_required("models.manage_graphs"), name="dispatch")
    def delete(self, request, graphid):
        if self.action == "delete_node":
            data = JSONDeserializer().deserialize(request.body)
            try:
                graph = Graph.objects.get(graphid=graphid)
                graph.delete_node(node=data.get("nodeid", None))
                return JSONResponse({})
            except GraphValidationError as e:
                return JSONErrorResponse(e.title, e.message)
        elif self.action == "delete_instances":
            try:
                graph = Graph.objects.get(graphid=graphid)
                resp = graph.delete_instances(userid=request.user.id)
                success = resp["success"]
                return JSONResponse(
                    {
                        "success": resp["success"],
                        "message": resp["message"],
                        "title": (
                            _("Resources Successfully Deleted from {graph}.")
                            if success
                            else _("Resources Unsuccessfully Deleted from {graph}.")
                        ).format(graph=graph.name),
                    }
                )
            except GraphValidationError as e:
                return JSONErrorResponse(e.title, e.message)
        elif self.action == "delete_graph":
            try:
                graph = Graph.objects.get(graphid=graphid)
                if graph.isresource:
                    graph.delete_instances(userid=request.user.id)
                graph.delete()

                try:
                    source_graph = Graph.objects.get(pk=graph.source_identifier_id)
                    source_graph.delete()
                except Graph.DoesNotExist:
                    pass  # no sourcee graph to delete

                return JSONResponse({"success": True})
            except GraphValidationError as e:
                return JSONErrorResponse(e.title, e.message)

        return HttpResponseNotFound()

    @staticmethod
    def validate_images_only_config(old_node_data, new_node_data):
        if (
            old_node_data.config.get("imagesOnly", None) is False
            and new_node_data["config"]["imagesOnly"]
        ):
            nodegroup_id = new_node_data["nodegroup_id"]
            for file_type in (
                models.TileModel.objects.filter(
                    nodegroup_id=nodegroup_id,
                    data__has_key=str(old_node_data.pk),
                )
                .annotate(
                    file_data=Func(
                        F(f"data__{old_node_data.pk}"),
                        function="JSONB_ARRAY_ELEMENTS",
                    )
                )
                .values_list(F("file_data__type"), flat=True)
                .distinct()
            ):
                if not file_type.startswith("image/"):
                    return False
        return True


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class GraphPublicationView(View):
    action = None

    def get(self, request, graphid):
        if self.action == "node_changes":
            graph = models.GraphModel.objects.get(pk=graphid)
            live_graph_id = graph.source_identifier_id or graph.pk
            live_nodes = self.get_nodes_by_key(*self.get_graph_rows(live_graph_id))

            publication_id = request.GET.get("publication_id")
            if publication_id:
                serialized_graph = models.PublishedGraph.objects.get(
                    publication_id=publication_id,
                    publication__graph_id=live_graph_id,
                    language=settings.LANGUAGE_CODE,
                ).serialized_graph
                changed_nodes = self.get_nodes_by_key(
                    serialized_graph["nodes"],
                    serialized_graph["edges"],
                    serialized_graph["nodegroups"],
                )
            else:
                draft_graph_id = models.GraphModel.objects.get(
                    source_identifier_id=live_graph_id
                ).pk
                draft_nodes, draft_edges, draft_nodegroups = self.get_graph_rows(
                    draft_graph_id
                )
                changed_nodes = self.get_nodes_by_key(
                    draft_nodes,
                    draft_edges,
                    draft_nodegroups,
                    source_ids={
                        str(node["nodeid"]): str(node["source_identifier_id"])
                        for node in draft_nodes
                        if node["source_identifier_id"]
                    },
                )

            return JSONResponse(
                {
                    "removed": self.get_node_change_labels(
                        {
                            key: node
                            for key, node in live_nodes.items()
                            if key not in changed_nodes
                        }
                    ),
                    "added": self.get_node_change_labels(
                        {
                            key: node
                            for key, node in changed_nodes.items()
                            if key not in live_nodes
                        }
                    ),
                }
            )
        return HttpResponseNotFound()

    @staticmethod
    def get_graph_rows(graph_id):
        nodes = models.Node.objects.filter(graph_id=graph_id)
        return (
            list(
                nodes.values(
                    "nodeid",
                    "name",
                    "nodegroup_id",
                    "istopnode",
                    "source_identifier_id",
                )
            ),
            list(
                models.Edge.objects.filter(graph_id=graph_id).values(
                    "domainnode_id", "rangenode_id"
                )
            ),
            list(
                models.NodeGroup.objects.filter(
                    pk__in=nodes.values("nodegroup_id")
                ).values("nodegroupid", "parentnodegroup_id")
            ),
        )

    @staticmethod
    def get_nodes_by_key(nodes, edges, nodegroups, source_ids=None):
        source_ids = source_ids or {}

        def source_id(value):
            return value and source_ids.get(str(value), str(value))

        parent_node_ids = {
            source_id(edge["rangenode_id"]): source_id(edge["domainnode_id"])
            for edge in edges
        }
        parent_nodegroup_ids = {
            source_id(nodegroup["nodegroupid"]): source_id(
                nodegroup["parentnodegroup_id"]
            )
            for nodegroup in nodegroups
        }
        nodes_by_id = {source_id(node["nodeid"]): node for node in nodes}

        def get_key(node_id):
            nodegroup_ids = []
            nodegroup_id = source_id(nodes_by_id[node_id]["nodegroup_id"])
            while nodegroup_id:
                nodegroup_ids.append(nodegroup_id)
                nodegroup_id = parent_nodegroup_ids.get(nodegroup_id)
            return (node_id, tuple(nodegroup_ids))

        def get_path(node_id):
            names = []
            while node_id in parent_node_ids:
                names.insert(0, nodes_by_id[node_id]["name"])
                node_id = parent_node_ids[node_id]
            return names

        return {
            get_key(node_id): {
                "path": get_path(node_id),
                "parent": get_key(parent_node_ids[node_id]),
            }
            for node_id, node in nodes_by_id.items()
            if not node["istopnode"]
        }

    @staticmethod
    def get_node_change_labels(changed_nodes):
        def get_top_key(key):
            while changed_nodes[key]["parent"] in changed_nodes:
                key = changed_nodes[key]["parent"]
            return key

        top_keys_to_counts = Counter(get_top_key(key) for key in changed_nodes)
        branches = []
        nodes = []
        for key in sorted(
            top_keys_to_counts, key=lambda key: changed_nodes[key]["path"]
        ):
            *ancestor_names, label = changed_nodes[key]["path"]
            node_count = top_keys_to_counts[key]
            if node_count > 1:
                label = ngettext(
                    "{name} ({count} node)", "{name} ({count} nodes)", node_count
                ).format(name=label, count=node_count)
            if ancestor_names:
                label = _("{name}, under {location}").format(
                    name=label, location=" > ".join(ancestor_names)
                )
            if node_count > 1:
                branches.append(label)
            else:
                nodes.append(label)
        return {"branches": branches, "nodes": nodes}

    def post(self, request, graphid):
        graph = Graph.objects.get(pk=graphid)

        if graph.source_identifier:
            source_graph = Graph.objects.get(pk=graph.source_identifier_id)
        else:
            source_graph = graph

        if self.action == "publish":
            try:
                with transaction.atomic():
                    data = JSONDeserializer().deserialize(request.body)
                    notes = data.get("notes")
                    should_update_resource_instance_data = data.get(
                        "shouldUpdateResourceInstanceData"
                    )

                    previous_publication_id = source_graph.publication_id
                    source_graph.promote_draft_graph_to_active_graph()
                    source_graph.publish(notes=notes, user=request.user)

                    if should_update_resource_instance_data:
                        update_resource_instance_data_based_on_graph_diff(
                            publication_id=source_graph.publication_id,
                            user=request.user,
                            from_publication_id=previous_publication_id,
                        )

                    return JSONResponse(
                        {
                            "title": _("Success!"),
                            "message": _(
                                "The graph has been successfully published. If you selected to update resource instance data, it will be updated based on the changes made."
                            ),
                        }
                    )
            except task_management.CeleryNotAvailableError:
                return JSONErrorResponse(
                    _("Celery Not Available"),
                    _(
                        "Could not establish a connection with celery. Please ensure celery is running before attempting to update business data."
                    ),
                )
            except Exception as e:
                logger.exception(e)
                return JSONErrorResponse(
                    _("Unable to process publication"),
                    _("Please contact your administrator if issue persists"),
                )

        elif self.action == "revert":
            try:
                try:
                    source_graph.delete_draft_graph()
                except Graph.DoesNotExist:
                    pass  # no draft_graph to delete

                source_graph.create_draft_graph()

                return JSONResponse(
                    {
                        "title": _("Success!"),
                        "message": _(
                            "The graph has been reverted. Please click the OK button to reload the page."
                        ),
                    }
                )
            except Exception as e:
                logger.exception(e)
                return JSONErrorResponse(
                    _("Unable to revert changes"),
                    _("Please contact your administrator if issue persists"),
                )

        elif self.action == "update_published_graphs":
            try:
                data = JSONDeserializer().deserialize(request.body)
                source_graph.update_published_graphs(
                    notes=data.get("notes"), user=request.user
                )

                return JSONResponse(
                    {
                        "title": _("Success!"),
                        "message": _(
                            "The published graphs have been successfully updated."
                        ),
                    }
                )
            except Exception as e:
                logger.exception(e)
                return JSONErrorResponse(
                    _("Unable to update published graphs"),
                    _("Please contact your administrator if issue persists"),
                )

        elif self.action == "restore_state_from_serialized_graph":
            try:
                published_graph = models.PublishedGraph.objects.get(
                    publication=source_graph.publication,
                    language=settings.LANGUAGE_CODE,
                )
                serialized_graph = published_graph.serialized_graph

                source_graph.restore_state_from_serialized_graph(serialized_graph)

                try:
                    source_graph.delete_draft_graph()
                except Graph.DoesNotExist:
                    pass  # no draft_graph to delete

                return JSONResponse(
                    {
                        "title": _("Success!"),
                        "message": _("The graph has been successfully restored."),
                    }
                )
            except Exception as e:
                logger.exception(e)
                return JSONErrorResponse(
                    _("Unable to process publication"),
                    _("Please contact your administrator if issue persists"),
                )

        elif self.action == "update_resource_instance_data":
            if resource_instance_data_update_in_progress(source_graph.pk):
                return JSONErrorResponse(
                    _("Update already in progress"),
                    _(
                        "These resources are already being updated. You will be notified when it is done."
                    ),
                    status=HTTPStatus.CONFLICT,
                )
            try:
                update_resource_instance_data_based_on_graph_diff(
                    publication_id=source_graph.publication_id,
                    user=request.user,
                )

                return JSONResponse(
                    {
                        "title": _("Success!"),
                        "message": _(
                            "Resource data is being updated to the current version of the graph. You will be notified when it is done."
                        ),
                    }
                )
            except task_management.CeleryNotAvailableError:
                return JSONErrorResponse(
                    _("Celery Not Available"),
                    _(
                        "Could not establish a connection with celery. Please ensure celery is running before attempting to update business data."
                    ),
                )
            except Exception as e:
                logger.exception(e)
                return JSONErrorResponse(
                    _("Unable to update resource data"),
                    _("Please contact your administrator if issue persists"),
                )


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class CardView(GraphBaseView):
    action = "update_card"

    def post(self, request, cardid=None):
        data = JSONDeserializer().deserialize(request.body)
        if self.action == "update_card":
            if data:
                card = Card(data)
                with transaction.atomic():
                    Card.objects.filter(pk=card.pk).select_for_update().first()
                    card.save()
                return JSONResponse(card)

        if self.action == "reorder_cards":
            if "cards" in data and len(data["cards"]) > 0:
                with transaction.atomic():
                    for card_data in data["cards"]:
                        card = models.CardModel.objects.get(pk=card_data["id"])
                        card.sortorder = card_data["sortorder"]
                        card.save()
                return JSONResponse(data["cards"])

        return HttpResponseNotFound()


class DatatypeTemplateView(TemplateView):
    def get(self, request, template="text"):
        return render(request, "views/components/datatypes/%s.htm" % template)


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class ModelHistoryView(GraphBaseView):
    def get(self, request, graphid):
        self.graph = Graph.objects.get(graphid=graphid)

        graphs_x_published_graphs = sorted(
            models.GraphXPublishedGraph.objects.filter(graph_id=graphid),
            key=lambda x: x.published_time,
            reverse=True,
        )

        user_ids_to_user_data = {}
        graph_publication_id_to_resource_instance_count = {}
        current_published_time = next(
            (
                graph_x_published_graph.published_time
                for graph_x_published_graph in graphs_x_published_graphs
                if str(graph_x_published_graph.publicationid)
                == str(self.graph.publication_id)
            ),
            None,
        )
        newer_resource_instance_count = 0

        for graph_x_published_graph in graphs_x_published_graphs:
            resource_instance_count = models.ResourceInstance.objects.filter(
                graph_publication_id=graph_x_published_graph.publicationid
            ).count()
            graph_publication_id_to_resource_instance_count[
                str(graph_x_published_graph.publicationid)
            ] = resource_instance_count

            if (
                current_published_time
                and graph_x_published_graph.published_time > current_published_time
            ):
                newer_resource_instance_count += resource_instance_count

            # changes datetime to human-readable format with local timezone
            graph_x_published_graph.published_time = (
                graph_x_published_graph.published_time.astimezone(
                    tz.tzlocal()
                ).strftime("%Y-%m-%d | %I:%M %p %Z")
            )

            if graph_x_published_graph.user and not user_ids_to_user_data.get(
                graph_x_published_graph.user.pk
            ):
                user_ids_to_user_data[graph_x_published_graph.user.pk] = {
                    "username": graph_x_published_graph.user.username,
                    "first_name": graph_x_published_graph.user.first_name,
                    "last_name": graph_x_published_graph.user.last_name,
                }

        context = self.get_context_data(
            main_script="views/graph/model-history",
            graph_publication_id=self.graph.publication_id,
            graphs_x_published_graphs=JSONSerializer().serialize(
                graphs_x_published_graphs
            ),
            user_ids_to_user_data=JSONSerializer().serialize(user_ids_to_user_data),
            graph_publication_id_to_resource_instance_count=JSONSerializer().serialize(
                graph_publication_id_to_resource_instance_count
            ),
            outdated_resource_instance_count=sum(
                count
                for publication_id, count in graph_publication_id_to_resource_instance_count.items()
                if publication_id != str(self.graph.publication_id)
            )
            + models.ResourceInstance.objects.filter(
                graph_id=graphid, graph_publication__isnull=True
            ).count(),
            newer_resource_instance_count=newer_resource_instance_count,
            resource_instance_data_update_in_progress=resource_instance_data_update_in_progress(
                graphid
            ),
        )
        context["nav"]["title"] = self.graph.name
        context["nav"]["help"] = {
            "title": _("Managing Published Graphs"),
            "templates": ["graph-publications-help"],
        }

        return render(request, "views/graph/model-history.htm", context)

    def post(self, request, graphid):
        if models.GraphModel.objects.filter(
            source_identifier_id=graphid, has_unpublished_changes=True
        ).exists():
            return JSONErrorResponse(
                _("Unable to restore this version"),
                _(
                    "The draft of this graph has unpublished changes. Publish or abandon the draft before restoring a version."
                ),
                status=HTTPStatus.CONFLICT,
            )

        publication_id = JSONDeserializer().deserialize(request.body)

        user_language = translation.get_language()
        publication = models.PublishedGraph.objects.get(
            publication_id=publication_id, language=user_language
        )
        serialized_graph = publication.serialized_graph
        graph = Graph.objects.get(pk=graphid)

        live_nodegroup_ids = {
            str(nodegroup_id)
            for nodegroup_id in models.Node.objects.filter(
                graph_id=graphid, nodegroup__isnull=False
            ).values_list("nodegroup_id", flat=True)
        }
        restored_nodegroup_ids = {
            nodegroup["nodegroupid"] for nodegroup in serialized_graph["nodegroups"]
        }
        live_permissions = graph.get_serialized_permissions()
        kept_values = {
            permissions_key: {
                **{
                    nodegroup_id: permissions
                    for nodegroup_id, permissions in serialized_graph.get(
                        permissions_key, {}
                    ).items()
                    if nodegroup_id not in live_nodegroup_ids
                },
                **{
                    nodegroup_id: permissions
                    for nodegroup_id, permissions in live_permissions[
                        permissions_key
                    ].items()
                    if nodegroup_id in restored_nodegroup_ids
                },
            }
            for permissions_key in ("group_permissions", "user_permissions")
        }
        kept_values["slug"] = graph.slug
        kept_values["resource_instance_lifecycle_id"] = (
            graph.resource_instance_lifecycle_id
        )
        kept_values["functions_x_graphs"] = models.FunctionXGraph.objects.filter(
            graph_id=graphid
        )
        kept_values = JSONDeserializer().deserialize(
            JSONSerializer().serialize(kept_values)
        )
        serialized_graph.update(kept_values)

        try:
            with transaction.atomic():
                graph.restore_state_from_serialized_graph(
                    serialized_graph=serialized_graph
                )
                for published_graph in models.PublishedGraph.objects.filter(
                    publication_id=publication_id
                ):
                    published_graph.serialized_graph = {
                        **published_graph.serialized_graph,
                        **kept_values,
                    }
                    published_graph.save(update_fields=["serialized_graph"])
        except Exception as e:
            logger.exception(e)
            return JSONErrorResponse(
                _("Unable to restore this version"),
                _("Please contact your administrator if issue persists"),
            )

        return JSONResponse(JSONSerializer().serialize({"success": True}))

    def delete(self, request, graphid):
        publication_id = JSONDeserializer().deserialize(request.body)
        publication = models.GraphXPublishedGraph.objects.get(pk=publication_id)
        if publication.graph.publication_id == publication.pk:
            return JSONErrorResponse(
                _("Unable to delete this version"),
                _(
                    "This is the current version of the graph. Restore another version before deleting it."
                ),
                status=HTTPStatus.CONFLICT,
            )
        try:
            publication.delete()
        except ProtectedError:
            return JSONErrorResponse(
                _("Unable to delete this version"),
                _(
                    "Some resources were saved under this version. Update them to the current version before deleting it."
                ),
                status=HTTPStatus.CONFLICT,
            )

        graphs_x_published_graphs = sorted(
            models.GraphXPublishedGraph.objects.filter(graph_id=graphid),
            key=lambda x: x.published_time,
            reverse=True,
        )

        for graph_x_published_graph in graphs_x_published_graphs:
            # changes datetime to human-readable format with local timezone
            graph_x_published_graph.published_time = (
                graph_x_published_graph.published_time.astimezone(
                    tz.tzlocal()
                ).strftime("%Y-%m-%d | %I:%M %p %Z")
            )

        return JSONResponse(JSONSerializer().serialize(graphs_x_published_graphs))


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class FunctionManagerView(GraphBaseView):
    action = ""

    def get(self, request, graphid):
        self.graph = Graph.objects.get(graphid=graphid)

        if self.graph.isresource:
            context = self.get_context_data(
                main_script="views/graph/function-manager",
                functions=JSONSerializer().serialize(models.Function.objects.all()),
                applied_functions=JSONSerializer().serialize(
                    models.FunctionXGraph.objects.filter(graph=self.graph)
                ),
                function_templates=models.Function.objects.exclude(
                    component__isnull=True
                ),
            )

            context["graphs"] = JSONSerializer().serialize(
                models.GraphModel.objects.all().exclude(
                    graphid=settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID
                ),
                exclude=["functions"],
            )
            context["nav"]["title"] = self.graph.name
            context["nav"]["menu"] = True
            context["nav"]["help"] = {
                "title": _("Managing Functions"),
                "templates": ["function-help"],
            }

            return render(request, "views/graph/function-manager.htm", context)
        else:
            return redirect("graph_designer", graphid=graphid)

    def post(self, request, graphid):
        data = JSONDeserializer().deserialize(request.body)
        self.graph = Graph.objects.get(graphid=graphid)
        with transaction.atomic():
            for item in data:
                (
                    functionXgraph,
                    created,
                ) = models.FunctionXGraph.objects.update_or_create(
                    pk=item["id"],
                    defaults={
                        "function_id": item["function_id"],
                        "graph_id": self.graph.graphid,
                        "config": item["config"],
                    },
                )
                item["id"] = functionXgraph.pk

                # run post function save hook
                func = functionXgraph.function.get_class_module()()
                try:
                    func.after_function_save(functionXgraph, request)
                except NotImplementedError:
                    pass

        return JSONResponse(data)

    def delete(self, request, graphid):
        data = JSONDeserializer().deserialize(request.body)
        self.graph = Graph.objects.get(graphid=graphid)
        with transaction.atomic():
            for item in data:
                functionXgraph = models.FunctionXGraph.objects.get(pk=item["id"])
                functionXgraph.delete()

        return JSONResponse(data)


class PermissionDataError(Exception):
    pass


@method_decorator(permission_required("models.manage_graphs"), name="dispatch")
class PermissionDataView(View):
    action = None

    def get_nodegroup_permissions(self):
        content_type = ContentType.objects.get_for_model(models.NodeGroup)
        return Permission.objects.filter(content_type=content_type)

    def get(self, request):
        if self.action == "get_permission_manager_data":
            identities = []
            for group in Group.objects.all():
                identities.append(
                    {
                        "name": group.name,
                        "type": "group",
                        "id": group.pk,
                        "default_permissions": group.permissions.all(),
                    }
                )
            for user in User.objects.filter(is_superuser=False):
                groups = []
                default_perms = []
                for group in user.groups.all():
                    groups.append(group.name)
                    default_perms = default_perms + list(group.permissions.all())
                identities.append(
                    {
                        "name": user.email or user.username,
                        "groups": ", ".join(groups),
                        "type": "user",
                        "id": user.pk,
                        "default_permissions": set(default_perms),
                    }
                )

            ret = {
                "identities": identities,
                "permissions": self.get_nodegroup_permissions(),
            }
            return JSONResponse(ret)

        try:
            nodegroup_ids = [
                str(uuid.UUID(str(nodegroup_id)))
                for nodegroup_id in JSONDeserializer().deserialize(
                    request.GET.get("nodegroupIds", "[]")
                )
            ]
        except (TypeError, ValueError):
            return JSONErrorResponse(
                _("Invalid request"),
                _("One or more nodegroup ids are invalid."),
                status=HTTPStatus.BAD_REQUEST,
            )
        identity_id = request.GET.get("identityId")
        identity_type = request.GET.get("identityType")

        try:
            if identity_type == "group":
                identity = Group.objects.get(pk=identity_id)
            else:
                identity = User.objects.get(pk=identity_id)
        except (Group.DoesNotExist, User.DoesNotExist, ValueError):
            return JSONErrorResponse(
                _("Identity not found"),
                _("The selected group or account does not exist."),
                status=HTTPStatus.NOT_FOUND,
            )

        return JSONResponse(
            self.get_permissions_for_identity(identity, identity_type, nodegroup_ids)
        )

    def get_permissions_for_identity(self, identity, identity_type, nodegroup_ids):
        """
        Returns explicit and effective nodegroup permissions for an identity,
        mirroring PermissionBackend.has_perm: explicit object permissions
        (user + the user's groups) win; otherwise model-level defaults apply.
        """
        nodegroup_permissions = self.get_nodegroup_permissions()
        content_type_id = ContentType.objects.get_for_model(models.NodeGroup).pk
        perm_lookup = {
            perm.pk: {"codename": perm.codename, "name": perm.name}
            for perm in nodegroup_permissions
        }
        read_permission_ids = {
            pk
            for pk, perm in perm_lookup.items()
            if perm["codename"] == "read_nodegroup"
        }

        def to_perms(permission_ids):
            return sorted(
                (perm_lookup[pk] for pk in permission_ids if pk in perm_lookup),
                key=lambda perm: perm["codename"],
            )

        object_filter = {
            "content_type_id": content_type_id,
            "object_pk__in": nodegroup_ids,
        }
        own_perms = {nodegroup_id: set() for nodegroup_id in nodegroup_ids}
        group_perms = {nodegroup_id: {} for nodegroup_id in nodegroup_ids}

        if identity_type == "group":
            rows = GroupObjectPermission.objects.filter(
                group=identity, **object_filter
            ).values_list("object_pk", "permission_id")
            for object_pk, permission_id in rows:
                own_perms[object_pk].add(permission_id)
            default_permission_ids = set(
                identity.permissions.filter(
                    content_type_id=content_type_id
                ).values_list("pk", flat=True)
            )
        else:
            rows = UserObjectPermission.objects.filter(
                user=identity, **object_filter
            ).values_list("object_pk", "permission_id")
            for object_pk, permission_id in rows:
                own_perms[object_pk].add(permission_id)
            group_rows = GroupObjectPermission.objects.filter(
                group__in=identity.groups.all(), **object_filter
            ).values_list("object_pk", "permission_id", "group__name")
            for object_pk, permission_id, group_name in group_rows:
                group_perms[object_pk].setdefault(group_name, set()).add(permission_id)
            default_permission_ids = set(
                nodegroup_permissions.filter(
                    Q(user=identity) | Q(group__user=identity)
                ).values_list("pk", flat=True)
            )

        ret = []
        for nodegroup_id in nodegroup_ids:
            explicit_ids = own_perms[nodegroup_id]
            inherited_ids = set().union(*group_perms[nodegroup_id].values())

            if explicit_ids:
                source = identity_type
                effective_ids = explicit_ids | inherited_ids
            elif inherited_ids:
                source = "group:" + ", ".join(sorted(group_perms[nodegroup_id]))
                effective_ids = inherited_ids
            else:
                # nodegroups without explicit perms are readable by everyone
                # (see get_nodegroups_by_perm_for_user_or_group); write/delete
                # fall back to model-level perms (see PermissionBackend.has_perm)
                source = "default"
                effective_ids = default_permission_ids | read_permission_ids

            effective = to_perms(effective_ids)
            if any(perm["codename"] == "no_access_to_nodegroup" for perm in effective):
                effective = to_perms(
                    pk
                    for pk, perm in perm_lookup.items()
                    if perm["codename"] == "no_access_to_nodegroup"
                )

            ret.append(
                {
                    "nodegroup_id": nodegroup_id,
                    # legacy key: explicit perms, falling back to group overrides
                    "perms": to_perms(explicit_ids or inherited_ids),
                    "explicit": to_perms(explicit_ids),
                    "effective": effective,
                    "source": source,
                }
            )
        return ret

    def post(self, request):
        data = JSONDeserializer().deserialize(request.body)
        try:
            self.apply_permissions(data)
        except PermissionDataError as e:
            return JSONErrorResponse(
                _("Unable to apply permissions"), str(e), status=HTTPStatus.BAD_REQUEST
            )
        return JSONResponse(data)

    def delete(self, request):
        data = JSONDeserializer().deserialize(request.body)
        try:
            self.apply_permissions(data, revert=True)
        except PermissionDataError as e:
            return JSONErrorResponse(
                _("Unable to reset permissions"), str(e), status=HTTPStatus.BAD_REQUEST
            )
        return JSONResponse(data)

    @staticmethod
    def get_nodegroup_id(card):
        # 'nodegroupid' is sent by the permission manager; the other keys are legacy
        try:
            nodegroup_id = (
                next(
                    (
                        card[key]
                        for key in ("nodegroupid", "nodegroup", "nodegroup_id")
                        if card.get(key)
                    ),
                    None,
                )
                or card["model"]["nodegroup_id"]
            )
            return str(uuid.UUID(str(nodegroup_id)))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise PermissionDataError(_("A selected card has no valid nodegroup."))

    def apply_permissions(self, data, revert=False):
        codenames = (
            []
            if revert
            else list(
                dict.fromkeys(
                    perm["codename"] for perm in data.get("selectedPermissions", [])
                )
            )
        )
        valid_codenames = set(
            self.get_nodegroup_permissions().values_list("codename", flat=True)
        )
        invalid_codenames = set(codenames) - valid_codenames
        if invalid_codenames:
            raise PermissionDataError(
                _("Invalid permissions: {codenames}").format(
                    codenames=", ".join(sorted(invalid_codenames))
                )
            )
        if "no_access_to_nodegroup" in codenames and len(codenames) > 1:
            raise PermissionDataError(
                _("'No Access' cannot be combined with other permissions.")
            )

        nodegroup_ids = {
            self.get_nodegroup_id(card) for card in data.get("selectedCards", [])
        }
        nodegroups = list(models.NodeGroup.objects.filter(pk__in=nodegroup_ids))
        if len(nodegroups) != len(nodegroup_ids):
            raise PermissionDataError(_("One or more selected cards do not exist."))

        with transaction.atomic():
            for identity in data.get("selectedIdentities", []):
                try:
                    if identity["type"] == "group":
                        identity_model = Group.objects.get(pk=identity["id"])
                    else:
                        identity_model = User.objects.get(pk=identity["id"])
                except (Group.DoesNotExist, User.DoesNotExist, KeyError, ValueError):
                    raise PermissionDataError(
                        _("The selected group or account does not exist.")
                    )

                for nodegroup in nodegroups:
                    # first remove all the current permissions
                    for perm in get_perms(identity_model, nodegroup):
                        remove_perm(perm, identity_model, nodegroup)

                    # then add the new permissions
                    for codename in codenames:
                        assign_perm(codename, identity_model, nodegroup)

            # keep published snapshots in sync so publish/revert don't restore stale permissions
            graph_ids = (
                models.Node.objects.filter(nodegroup_id__in=nodegroup_ids)
                .values_list("graph_id", flat=True)
                .distinct()
            )
            for graph in Graph.objects.filter(
                pk__in=graph_ids, source_identifier__isnull=True
            ):
                graph.sync_published_graph_permissions()

            transaction.on_commit(lambda: caches["user_permission"].clear())


class IconDataView(View):
    def get(self, request):
        icons = models.Icon.objects.order_by("name")
        data = {"icons": JSONSerializer().serializeToPython(icons)}
        return JSONResponse(data)


class NodegroupView(View):
    action = "exportable"

    def get(self, request):
        nodegroupid = None
        try:
            nodegroupid = uuid.UUID(str(request.GET.get("nodegroupid")))
        except Exception as e:
            print(e)
        if self.action == "exportable":
            res = []
            if nodegroupid is not None:
                nodegroup = models.NodeGroup.objects.get(nodegroupid=nodegroupid)
                exportable = (
                    False if nodegroup.exportable is None else nodegroup.exportable
                )
                res.append({"exportable": exportable})
                return JSONResponse(res)
            else:
                return HttpResponseNotFound()

    def post(self, request):
        nodegroupid = None
        try:
            nodegroupid = uuid.UUID(str(request.POST.get("nodegroupid")))
        except Exception as e:
            print(e)
        if self.action == "exportable" and nodegroupid is not None:
            exportable = json.loads(request.POST.get("exportable"))

            nodegroup = models.NodeGroup.objects.select_for_update().filter(
                nodegroupid=nodegroupid
            )
            with transaction.atomic():
                for ng in nodegroup:
                    ng.exportable = exportable
                    ng.save()

            return JSONResponse({"nodegroup": nodegroupid, "status": "success"})

        return HttpResponseNotFound()
