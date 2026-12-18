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

from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.models.resource import Resource
from arches.app.utils.betterJSONSerializer import JSONSerializer, JSONDeserializer
from django.utils.translation import gettext as _
from django.views.generic import TemplateView
from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.utils.permission_backend import (
    get_createable_resource_models,
    user_is_resource_reviewer,
    get_editable_resource_types,
    get_resource_types_by_perm,
    user_can_read_map_layers,
)


class BaseManagerView(TemplateView):
    template_name = ""

    def get_context_data(self, **kwargs):
        context = super(BaseManagerView, self).get_context_data(**kwargs)
        context["system_settings_graphid"] = settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID
        context["graph_models"] = []
        context["graphs"] = "[]"
        context["plugins"] = []
        for plugin in models.Plugin.objects.all():
            if self.request.user.has_perm("view_plugin", plugin):
                context["plugins"].append(plugin)

        createable = list(get_createable_resource_models(self.request.user))
        createable.sort(key=lambda x: x.name.lower())
        context["createable_resources"] = JSONSerializer().serialize(
            createable,
            exclude=[
                "functions",
                "ontology",
                "isresource",
                "version",
                "deploymentdate",
                "deploymentfile",
                "author",
            ],
        )

        context["notifications"] = models.UserXNotification.objects.filter(
            recipient=self.request.user, isread=False
        )
        context["nav"] = {
            "icon": "fa fa-chevron-circle-right",
            "title": "",
            "help": {
                # title:'',template:'' (leave this commented out)
            },
            "menu": False,
            "search": True,
            "notifs": True,
            "res_edit": False,
            "login": True,
            "print": False,
        }
        context["user_is_reviewer"] = user_is_resource_reviewer(self.request.user)
        context["user_can_edit"] = (
            len(get_editable_resource_types(self.request.user)) > 0
        )
        context["user_can_read"] = (
            len(
                get_resource_types_by_perm(
                    self.request.user,
                    [
                        "models.write_nodegroup",
                        "models.delete_nodegroup",
                        "models.read_nodegroup",
                    ],
                )
            )
            > 0
        )
        context["app_name"] = settings.APP_NAME
        context["show_language_swtich"] = settings.SHOW_LANGUAGE_SWITCH
        return context


class MapBaseManagerView(BaseManagerView):
    def get_context_data(self, **kwargs):
        context = super(MapBaseManagerView, self).get_context_data(**kwargs)
        datatype_factory = DataTypeFactory()
        geom_nodes = (
            models.Node.objects.filter(
                graph__isresource=True,
                graph__is_active=True,
                graph__source_identifier__isnull=True,
                datatype__in=models.DDataType.objects.filter(isgeometric=True),
            )
            .exclude(graph__graphid=settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID)
            .select_related("nodegroup")
        )
        resource_layers = []
        resource_sources = []
        for node in geom_nodes:
            if self.request.user.has_perm("read_nodegroup", node.nodegroup):
                datatype = datatype_factory.get_instance(node.datatype)
                map_source = datatype.get_map_source(node)
                if map_source is not None:
                    resource_sources.append(map_source)
                    map_layer = datatype.get_map_layer(node)
                    if map_layer is not None:
                        resource_layers.append(map_layer)

        context["geom_nodes"] = geom_nodes
        context["resource_map_layers"] = resource_layers
        context["resource_map_sources"] = resource_sources

        map_layers = user_can_read_map_layers(self.request.user)
        map_layer_ids = {map_layer.pk for map_layer in map_layers}

        # only withhold sources used by layers that the user cannot read, sources not
        # used by any layer are still sent (e.g. related resources map card sources)
        permitted_map_sources = set()
        restricted_map_sources = set()
        for map_layer in models.MapLayer.objects.all():
            if map_layer.layerdefinitions:
                for layer_definition in map_layer.layerdefinitions:
                    source = layer_definition.get("source")
                    if isinstance(source, str):
                        if map_layer.pk in map_layer_ids:
                            permitted_map_sources.add(source)
                        else:
                            restricted_map_sources.add(source)

        context["map_layers"] = map_layers
        context["map_sources"] = models.MapSource.objects.exclude(
            name__in=restricted_map_sources - permitted_map_sources
        )

        return context
