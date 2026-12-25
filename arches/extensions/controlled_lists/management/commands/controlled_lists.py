from urllib.parse import urlparse, urlunparse, urlsplit, urlunsplit
from django.core.management.base import BaseCommand, CommandError
from django.core import management
from django.db import connection, models, transaction
from django.db.models.expressions import CombinedExpression
from django.db.models.fields.json import KT
from django.db.models.functions import Cast, Concat
from django.utils.translation import gettext as _, ngettext
import uuid

from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models.fields.i18n import I18n_JSONField
from arches.app.models.graph import Graph
from arches.app.models.models import (
    Language,
    Node,
    Value,
    Widget,
    User,
)
from arches.app.models.system_settings import settings as settings
from arches.extensions.controlled_lists.models import List, ListItem, ListItemValue
from arches.extensions.controlled_lists.etl_modules.migrate_to_reference_datatype import (
    MigrateToReferenceDatatype,
)


class Command(BaseCommand):
    """
    Commands for running controlled list operations

    """

    def add_arguments(self, parser):
        parser.add_argument(
            "-o",
            "--operation",
            action="store",
            dest="operation",
            required=True,
            choices=[
                "migrate_collections_to_controlled_lists",
                "migrate_concept_nodes_to_reference_datatype",
                "extract_domain_values_to_controlled_lists",
                "migrate_domain_nodes_to_reference_datatype",
                "migrate_tile_data_to_reference_datatype",
                "change_url_base",
            ],
            help=_("The operation to perform"),
        )

        parser.add_argument(
            "-li",
            "--lists",
            action="store",
            dest="lists",
            default=False,
            help=_(
                "A comma separated list of the listids of the resources you would like to change the url base for.  If not provided, all controlled lists will be updated."
            ),
        )

        parser.add_argument(
            "-co",
            "--collections",
            action="store",
            dest="collections_to_migrate",
            nargs="*",
            help=_(
                "One or more collections to migrate to controlled lists. "
                "To migrate all collections, provide an empty string ('') as the only argument."
            ),
        )

        parser.add_argument(
            "-ho",
            "--host",
            action="store",
            dest="host",
            default="http://localhost:8000/plugins/controlled-list-manager/item/",
            help=_("Provide a host for URI generation. Default is localhost"),
        )

        parser.add_argument(
            "-ow",
            "--overwrite",
            action="store_true",
            dest="overwrite",
            default=False,
            help=_(
                "Overwrite the entire controlled list and its list items/values. Default false."
            ),
        )

        parser.add_argument(
            "-psl",
            "--preferred_sort_language",
            action="store",
            dest="preferred_sort_language",
            default="en",
            help=_("The language to use for sorting preferred labels. Default 'en'"),
        )

        parser.add_argument(
            "-g",
            "--graph",
            action="store",
            dest="graph",
            help=_(
                "The graphid or slug which associated concept nodes will be migrated to use the reference datatype"
            ),
        )

        parser.add_argument(
            "-n",
            "--node-aliases",
            action="store",
            dest="node_aliases",
            nargs="+",
            help=_(
                "One or more node aliases to migrate. If omitted, all domain/domain-list nodes in the graph are migrated."
            ),
        )

        parser.add_argument(
            "--origin",
            action="store",
            dest="origin",
            choices=["concept", "domain"],
            help=_(
                "Legacy datatype origin: 'concept' for concept/concept-list nodes, 'domain' for domain-value/domain-value-list nodes."
            ),
        )

        parser.add_argument(
            "-l",
            "--language",
            action="store",
            dest="language",
            default=None,
            help=_(
                "Language code for label fallback resolution. Defaults to LANGUAGE_CODE from settings."
            ),
        )

    def handle(self, *args, **options):
        if options["operation"] == "migrate_collections_to_controlled_lists":
            psl = options["preferred_sort_language"]
            try:
                Language.objects.get(code=psl)
            except Language.DoesNotExist:
                raise CommandError(
                    _(
                        "The preferred sort language, {0}, does not exist in the database."
                    ).format(psl)
                )

            if not options["overwrite"]:
                for collection_name in options["collections_to_migrate"]:
                    if List.objects.filter(name=collection_name).exists():
                        raise CommandError(
                            _("The controlled list '{name}' already exists.").format(
                                name=collection_name
                            )
                        )

            self.migrate_collections_to_controlled_lists(
                collections_to_migrate=options["collections_to_migrate"],
                host=options["host"],
                overwrite=options["overwrite"],
                preferred_sort_language=psl,
            )
        elif options["operation"] == "migrate_concept_nodes_to_reference_datatype":
            graph = self._resolve_graph(options["graph"])
            self.migrate_concept_nodes_to_reference_datatype(graph)
        elif options["operation"] == "extract_domain_values_to_controlled_lists":
            graph = self._resolve_graph(options["graph"])
            self.extract_domain_values_to_controlled_lists(
                graph=graph,
                node_aliases=options.get("node_aliases") or [],
                overwrite=options["overwrite"],
                host=options["host"],
            )
        elif options["operation"] == "migrate_domain_nodes_to_reference_datatype":
            graph = self._resolve_graph(options["graph"])
            node_aliases = options.get("node_aliases") or []
            self.migrate_domain_nodes_to_reference_datatype(
                graph, node_aliases=node_aliases
            )
        elif options["operation"] == "migrate_tile_data_to_reference_datatype":
            graph = self._resolve_graph(options["graph"])
            origin = options.get("origin")
            self.migrate_tile_data_to_reference_datatype(
                graph=graph,
                origin=origin,
                language=options.get("language"),
            )
        elif options["operation"] == "change_url_base":
            if not options["host"] or options["host"] is None:
                raise CommandError(_("Please provide a target host"))
            if options["lists"]:
                list_ids = options["lists"].split(",")
            else:
                list_ids = []
            self.bulk_change_url_base(
                target_hostname=options["host"], list_ids=list_ids
            )

    def migrate_collections_to_controlled_lists(
        self,
        collections_to_migrate,
        host,
        overwrite,
        preferred_sort_language,
    ):
        """
        Wrapper around __arches_migrate_collections_to_clm Postgres function to migrate
        concept collections to controlled lists for use in the controlled list manager plugin.
        Takes in a list of collection names to migrate, a host URL for URI generation,
        a language code to use for develop sort order of list items based on prefLabel in that language,
        and an overwrite boolean to determine whether to overwrite existing controlled lists or not.

        Example usage:
            python manage.py controlled_lists
                -o migrate_collections_to_controlled_lists
                -co 'Johns list' 'Getty AAT'
                -ho 'http://localhost:8000/plugins/controlled-list-manager/item/'
                -psl 'fr'
                -ow

            for collections that contain an apostrophe, wrap the concept in double quotes, e.g. "John''s list"

        """

        collections_in_db = list(
            Value.objects.filter(
                value__in=collections_to_migrate,
                valuetype__in=["prefLabel", "identifier"],
                concept__nodetype="Collection",
            ).values_list("value", flat=True)
        )

        if len(collections_to_migrate) == 1 and collections_to_migrate[0] == "":
            collections_in_db = list(
                Value.objects.filter(
                    valuetype__in=["prefLabel", "identifier"],
                    concept__nodetype="Collection",
                ).values_list("value", flat=True)
            )

            if len(collections_in_db) == 0:
                self.stderr.write(
                    _(
                        "No collections were found in the database to migrate to controlled lists."
                    )
                )

        if len(collections_in_db) == 0:
            self.stderr.write(
                _(
                    "No collections were found in the database for the provided collection names."
                )
            )

        failed_collections = [
            collection
            for collection in collections_to_migrate
            if collection not in collections_in_db and collection != ""
        ]

        if len(failed_collections) > 0:
            self.stderr.write(
                "Failed to find the following collections in the database: %s"
                % ", ".join(failed_collections)
            )

        if len(collections_in_db) > 0:
            cursor = connection.cursor()
            cursor.execute(
                """
                select * from __arches_migrate_collections_to_clm(
                    %s::text[], %s, %s::boolean, %s
                );
                """,
                [collections_in_db, host, overwrite, preferred_sort_language],
            )
            result = cursor.fetchone()
            self.stdout.write(result[0])

    def extract_domain_values_to_controlled_lists(
        self, graph, node_aliases, overwrite, host
    ):
        """
        Creates a controlled list for each domain/domain-list node in the given graph,
        using the node alias as the list name and the domain option id as the list item id.
        URIs are minted as <host>/<option-id>.

        Example usage:
            python manage.py controlled_lists
                -o extract_domain_values_to_controlled_lists
                -g <graphid-or-slug>
                -ho http://localhost:8000/plugins/controlled-list-manager/item/

            python manage.py controlled_lists
                -o extract_domain_values_to_controlled_lists
                -g <graphid-or-slug>
                -n <node-alias-1> <node-alias-2>
                -ho http://localhost:8000/plugins/controlled-list-manager/item/
                --overwrite
        """
        graph = self._resolve_graph(graph)

        nodes_qs = Node.objects.filter(
            graph=graph,
            datatype__in=["domain-value", "domain-value-list"],
        )
        if node_aliases:
            nodes_qs = nodes_qs.filter(alias__in=node_aliases)

        nodes = list(nodes_qs)

        if not nodes:
            raise CommandError(
                _(
                    "No domain/domain-list nodes found for graph '{graph}' with aliases: {aliases}"
                ).format(graph=graph.name, aliases=", ".join(node_aliases))
                if node_aliases
                else _("No domain/domain-list nodes found for graph '{graph}'").format(
                    graph=graph.name
                )
            )

        if node_aliases:
            found_aliases = {n.alias for n in nodes}
            missing = set(node_aliases) - found_aliases
            if missing:
                raise CommandError(
                    _("Could not find domain nodes with aliases: {0}").format(
                        ", ".join(sorted(missing))
                    )
                )

        if not overwrite:
            for node in nodes:
                if List.objects.filter(name=f"{node.alias}_{node.nodeid}").exists():
                    raise CommandError(
                        _(
                            "A controlled list named '{name}' already exists. "
                            "Use --overwrite to replace it."
                        ).format(name=f"{node.alias}_{node.nodeid}")
                    )

        default_language = Language.objects.filter(isdefault=True).first()

        with transaction.atomic():
            for node in nodes:
                list_name = f"{node.alias}_{node.nodeid}"
                options = (node.config or {}).get("options", [])
                if not options:
                    self.stdout.write(
                        self.style.WARNING(
                            _("Node '{alias}' has no options, skipping.").format(
                                alias=node.alias
                            )
                        )
                    )
                    continue

                if overwrite:
                    List.objects.filter(name=list_name).delete()

                controlled_list = List.objects.create(name=list_name)

                new_list_items = []
                new_list_item_values = []

                new_ids_for_current_node = {
                    uuid.UUID(option["id"]) for option in options
                }
                existing_ids = set(
                    ListItem.objects.filter(
                        id__in=new_ids_for_current_node
                    ).values_list("id", flat=True)
                )

                for sortorder, option in enumerate(options):
                    desired_id = uuid.UUID(option["id"])
                    if desired_id in existing_ids:
                        item_id = uuid.uuid4()
                    else:
                        item_id = desired_id
                    list_item = ListItem(
                        id=item_id,
                        uri=f"{host.rstrip('/')}/{desired_id}",
                        list=controlled_list,
                        sortorder=sortorder,
                        parent=None,
                    )
                    new_list_items.append(list_item)

                    text = option.get("text", "")
                    if isinstance(text, dict):
                        for lang_code, label in text.items():
                            if label:
                                new_list_item_values.append(
                                    ListItemValue(
                                        list_item=list_item,
                                        valuetype_id="prefLabel",
                                        language_id=lang_code,
                                        value=label,
                                    )
                                )
                    elif isinstance(text, str) and text and default_language:
                        new_list_item_values.append(
                            ListItemValue(
                                list_item=list_item,
                                valuetype_id="prefLabel",
                                language_id=default_language.code,
                                value=text,
                            )
                        )

                ListItem.objects.bulk_create(new_list_items)
                ListItemValue.objects.bulk_create(new_list_item_values)

                self.stdout.write(
                    self.style.SUCCESS(
                        ngettext(
                            "Created controlled list '{name}' with {count} item from node '{node}'.",
                            "Created controlled list '{name}' with {count} items from node '{node}'.",
                            len(new_list_items),
                        ).format(
                            name=controlled_list.name,
                            count=len(new_list_items),
                            node=node.alias,
                        )
                    )
                )

    def migrate_concept_nodes_to_reference_datatype(self, graph):
        source_graph, draft_graph = self._resolve_draft_graph(graph)

        nodes = (
            Node.objects.filter(
                graph=draft_graph,
                datatype__in=["concept", "concept-list"],
                is_immutable=False,
            )
            .annotate(
                collection_id=Cast(
                    KT("config__rdmCollection"),
                    output_field=models.UUIDField(),
                )
            )
            .prefetch_related("cardxnodexwidget_set")
        )

        if len(nodes) == 0:
            raise CommandError(
                _("No concept/concept-list nodes found for the {0} graph").format(
                    source_graph.name
                )
            )

        REFERENCE_SELECT_WIDGET = Widget.objects.get(name="reference-select-widget")
        REFERENCE_FACTORY = DataTypeFactory().get_instance("reference")
        controlled_list_ids = List.objects.all().values_list("id", flat=True)

        errors = []
        # Check that collections have been migrated to controlled lists
        for node in nodes:
            if node.collection_id not in controlled_list_ids:
                errors.append(
                    {"node_alias": node.alias, "collection_id": node.collection_id}
                )
        if errors:
            self.stderr.write(
                _(
                    "The following collections for the associated nodes have not been migrated to controlled lists:"
                )
            )
            for error in errors:
                self.stderr.write(
                    _("Node alias: {0}, Collection ID: {1}").format(
                        error["node_alias"], error["collection_id"]
                    )
                )
        else:
            with transaction.atomic():
                for node in nodes:

                    new_config = dict(node.config or {})
                    new_config.update(
                        {
                            "multiValue": (
                                True if node.datatype == "concept-list" else False
                            ),
                            "controlledList": str(node.collection_id),
                        }
                    )
                    new_config.pop("rdmCollection", None)
                    node.config = new_config
                    node.datatype = "reference"
                    node.full_clean()
                    node.save()

                    for cross_record in self._annotate_cross_record(node):
                        self._finalize_widget_as_reference(
                            node,
                            cross_record,
                            "concept",
                            REFERENCE_SELECT_WIDGET,
                            REFERENCE_FACTORY,
                        )

            updated_graph = source_graph.promote_draft_graph_to_active_graph()
            updated_graph.publish(
                notes="Migrated concept/concept-list nodes to reference datatype"
            )

            self.stdout.write(
                _(
                    "All concept/concept-list nodes for the {0} graph have been successfully migrated to reference datatype"
                ).format(source_graph.name)
            )

    def migrate_domain_nodes_to_reference_datatype(self, graph, node_aliases=None):
        source_graph, draft_graph = self._resolve_draft_graph(graph)

        nodes = (
            Node.objects.filter(
                graph=draft_graph,
                datatype__in=["domain-value", "domain-value-list"],
                is_immutable=False,
                **({"alias__in": node_aliases} if node_aliases else {}),
            )
            .annotate(
                controlled_list_name=Concat(
                    models.F("alias"),
                    models.Value("_"),
                    Cast(
                        models.F("source_identifier_id"),
                        output_field=models.CharField(),
                    ),
                    output_field=models.CharField(),
                )
            )
            .prefetch_related("cardxnodexwidget_set")
        )

        if len(nodes) == 0:
            raise CommandError(
                _("No domain/domain-list nodes found for the {0} graph").format(
                    source_graph.name
                )
            )

        REFERENCE_SELECT_WIDGET = Widget.objects.get(name="reference-select-widget")
        REFERENCE_FACTORY = DataTypeFactory().get_instance("reference")
        controlled_lists = List.objects.all()
        controlled_lists_lookup = {lst.name: str(lst.pk) for lst in controlled_lists}

        errors = []
        # Check that domain values have been migrated to controlled lists
        for node in nodes:
            if node.controlled_list_name not in controlled_lists_lookup.keys():
                errors.append(
                    {
                        "node_alias": node.alias,
                        "controlled_list_name": node.controlled_list_name,
                    }
                )
        if errors:
            self.stderr.write(
                _(
                    "The following domain values for the associated nodes have not been migrated to controlled lists:"
                )
            )
            for error in errors:
                self.stderr.write(
                    _("Node alias: {0}, Controlled List Name: {1}").format(
                        error["node_alias"], error["controlled_list_name"]
                    )
                )
        else:
            with transaction.atomic():
                for node in nodes:
                    expected_list_name = f"{node.alias}_{node.source_identifier_id}"
                    controlled_list_id = controlled_lists_lookup.get(expected_list_name)

                    multi_value = (
                        True if node.datatype == "domain-value-list" else False
                    )
                    # Preserve options so the migrate-to-reference-datatype
                    # ETL module can do label fallback against the legacy
                    # option-id -> text mapping when a tile value's id does
                    # not directly resolve to a ListItem.
                    new_config = dict(node.config or {})
                    new_config.update(
                        {
                            "multiValue": multi_value,
                            "controlledList": controlled_list_id,
                        }
                    )
                    node.config = new_config
                    node.datatype = "reference"
                    node.full_clean()
                    node.save()

                    for cross_record in self._annotate_cross_record(node):
                        self._finalize_widget_as_reference(
                            node,
                            cross_record,
                            "domain",
                            REFERENCE_SELECT_WIDGET,
                            REFERENCE_FACTORY,
                        )

            updated_graph = source_graph.promote_draft_graph_to_active_graph()
            updated_graph.publish(
                notes="Migrated domain-value/domain-value-list nodes to reference datatype"
            )

            self.stdout.write(
                _(
                    "All domain-value/domain-value-list nodes for the {0} graph have been successfully migrated to reference datatype"
                ).format(source_graph.name)
            )

    def _resolve_graph(self, graph):
        if not graph or graph is None:
            raise CommandError(
                _("Please provide a valid graph id or slug with -g/--graph")
            )
        if isinstance(graph, Graph):
            return graph
        try:
            uuid.UUID(graph)
            query = models.Q(graphid=graph, source_identifier=None)
        except ValueError:
            query = models.Q(slug=graph, source_identifier=None)
        try:
            return Graph.objects.get(query)
        except Graph.DoesNotExist as e:
            raise CommandError(e)

    def _resolve_draft_graph(self, graph):
        source_graph = self._resolve_graph(graph)
        draft_graph = source_graph.draft.first()
        if not draft_graph:
            draft_graph = source_graph.create_draft_graph()
        return source_graph, draft_graph

    def _annotate_cross_record(self, node):
        return node.cardxnodexwidget_set.annotate(
            config_without_options=CombinedExpression(
                models.F("config"),
                "-",
                models.Value("options", output_field=models.CharField()),
                output_field=I18n_JSONField(),
            )
        )

    def _finalize_widget_as_reference(
        self, node, cross_record, origin, REFERENCE_SELECT_WIDGET, REFERENCE_FACTORY
    ):
        # work around for i18n as_sql method issue detailed here: https://github.com/archesproject/arches/issues/11473
        cross_record.config = {}
        cross_record.save()

        # TODO: when upgrading to Arches 8.2, default values live on the node, not the widget
        # this commit will essentially need to be undone
        original_default_value = cross_record.config_without_options.get(
            "defaultValue", None
        )
        if original_default_value:
            new_default_value = []
            controlled_list = node.config.get("controlledList")
            config = {"controlledList": controlled_list}
            if isinstance(original_default_value, str):
                original_default_value = [original_default_value]
            if origin == "concept":
                for value in original_default_value:
                    value_rec = Value.objects.get(pk=value)
                    new_value = REFERENCE_FACTORY.transform_value_for_tile(
                        value=value_rec.value,
                        **config,
                    )
                    if isinstance(new_value, list):
                        new_default_value.append(new_value[0])
                    else:
                        raise CommandError(
                            _(
                                "Failed to convert original default value: {value} in list: {controlled_list} for node: {node} into a reference datatype instance"
                            ).format(
                                value=value_rec.value,
                                controlled_list=controlled_list,
                                node=node.name,
                            )
                        )
            elif origin == "domain":
                options = node.config.get("options", [])
                for value in original_default_value:
                    # first pass transform from domain value id UUID
                    # new_value = REFERENCE_FACTORY.transform_value_for_tile(
                    #     value=value,
                    #     **config,
                    # )
                    new_value = None
                    # if transform failed, presumably because a new id was minted, get the label to transform
                    if not new_value:
                        options = node.config["options"]
                        text = [
                            option["text"]
                            for option in options
                            if option["id"] == value
                        ]
                        new_value = REFERENCE_FACTORY.transform_value_for_tile(
                            value=list(text[0].values())[0] if text else "",
                            **config,
                        )
                    if isinstance(new_value, list):
                        new_default_value.append(new_value[0])
                    else:
                        raise CommandError(
                            _(
                                "Failed to convert original default value: {value} in list: {controlled_list} for node: {node} into a reference datatype instance"
                            ).format(
                                value=value,
                                controlled_list=controlled_list,
                                node=node.name,
                            )
                        )
            if new_default_value:
                cross_record.config_without_options["defaultValue"] = new_default_value
            else:
                cross_record.config_without_options["defaultValue"] = None

        cross_record.config = cross_record.config_without_options
        cross_record.widget = REFERENCE_SELECT_WIDGET
        cross_record.full_clean()
        cross_record.save()

    def migrate_tile_data_to_reference_datatype(self, graph, origin, language=None):
        editor = MigrateToReferenceDatatype(
            loadid=str(uuid.uuid4()),
            userid=User.objects.get(username="admin").pk,
            graph_id=str(graph.pk),
            origin=origin,
            language_code=language or settings.LANGUAGE_CODE,
        )
        result = editor.write(request=None)
        if not result or not result["success"]:
            message = (
                result["data"].get("message", _("Migration failed"))
                if result
                else _("Migration failed")
            )
            raise CommandError(message)
        self.stdout.write(
            self.style.SUCCESS(
                _(
                    "Tile data migration complete (graph={graph}, origin={origin})."
                ).format(graph=graph.pk, origin=origin)
            )
        )

    # Replaces the base URL for all list items in all controlled lists
    def bulk_change_url_base(self, target_hostname: str, list_ids: list) -> str:
        normalized_url = self._normalize_url(target_hostname)
        try:
            with transaction.atomic():
                list_items_to_update = []
                list_item_query = ListItem.objects.all()
                if list_ids:
                    list_item_query = list_item_query.filter(list_id__in=list_ids)
                for list_item in list_item_query.all():
                    new_uri = self._replace_hostname(list_item.uri, normalized_url)
                    list_item.uri = new_uri
                    list_items_to_update.append(list_item)
                ListItem.objects.bulk_update(list_items_to_update, ["uri"])
        except Exception as e:
            self.stderr.write(
                _("Could not change base url: {error}").format(error=str(e))
            )
            return

        self.stdout.write(_("Successfully changed URL base."))

    # Ensure that the URL has a scheme and is properly formatted
    def _normalize_url(self, url, default_scheme="https"):
        if not url.startswith("//") and "://" not in url:
            url = f"{default_scheme}://{url.lstrip('/')}"

        parts = urlsplit(url)

        scheme = parts.scheme or default_scheme

        if parts.port is not None:
            is_http_default = scheme == "http" and parts.port == 80
            is_https_default = scheme == "https" and parts.port == 443

            if is_http_default or is_https_default:
                netloc = parts.hostname
            else:
                netloc = parts.netloc
        else:
            netloc = parts.netloc

        return urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))

    # Replace the hostname in a given URL with the target hostname
    def _replace_hostname(self, url_string: str, target_hostname: str) -> str:
        try:
            normalized_target = urlparse(target_hostname)
            parsed_url = urlparse(url_string)

            # Should never happen - but abandon ship if it does
            if not parsed_url.netloc:
                print(
                    _(
                        "Warning: Invalid URL format, missing network location: {url}"
                    ).format(url=url_string)
                )
                return url_string

            new_netloc = normalized_target.netloc
            new_scheme = normalized_target.scheme

            updated_url = urlunparse(
                (
                    new_scheme,
                    new_netloc,
                    parsed_url.path,
                    parsed_url.params,
                    parsed_url.query,
                    parsed_url.fragment,
                )
            )

            return updated_url

        except Exception as e:
            print(
                _("An error occurred while processing the URL: {error}").format(error=e)
            )
            return url_string
