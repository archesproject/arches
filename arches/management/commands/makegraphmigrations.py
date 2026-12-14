"""Generate graph migrations from the graphs in this database.

Schema and data operations get separate migrations: deferred graph foreign keys need
a transaction, and chunked data operations cannot run inside one.
"""

import os
import sysconfig
import uuid

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, migrations, transaction
from django.db.migrations.autodetector import MigrationAutodetector
from django.utils.translation import gettext as _

from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.utils.data_management.resource_graphs import (
    exporter as ResourceGraphExporter,
)
from arches.db.graph_migrations import labels
from arches.db.graph_migrations.autodetector import changes_for_graphs
from arches.db.graph_migrations.loader import (
    GRAPH_MIGRATIONS_MODULE_NAME,
    GraphMigrationLoader,
)
from arches.db.graph_migrations.operations.graph import CreateGraph
from arches.db.graph_migrations.operations.node import AlterNode
from arches.db.graph_migrations.operations.nodegroup import AlterNodeGroup
from arches.db.graph_migrations.recorder import GraphMigrationRecorder
from arches.db.graph_migrations.state import canonical_graph
from arches.db.graph_migrations.writer import GraphMigrationWriter


class Command(BaseCommand):
    @property
    def help(self):
        return _("Creates graph migrations from the graphs in this database.")

    def add_arguments(self, parser):
        parser.add_argument("app_label", help=_("Arches application to generate for."))
        parser.add_argument(
            "--graph",
            "-g",
            action="append",
            dest="graphs",
            default=[],
            metavar="GRAPH",
            help=_(
                "Id or slug of a graph to bring under this application's graph migrations. Repeatable."
            ),
        )
        parser.add_argument("--name", "-n", help=_("Name for the generated migration."))
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help=_("Show what would be generated, and write nothing."),
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help=_(
                "Exit non-zero if this database has graph changes no graph migration describes. Writes nothing."
            ),
        )

    def handle(self, *args, **options):
        self.verbosity = options["verbosity"]
        app_label = options["app_label"]
        app_config = apps.get_app_config(app_label)
        if not getattr(app_config, "is_arches_application", False):
            raise CommandError(
                _("'{app_label}' is not an Arches application.").format(
                    app_label=app_label
                )
            )
        if options["name"] and not options["name"].isidentifier():
            raise CommandError(
                _(
                    "'{name}' is not a valid migration name. Use letters, digits and underscores."
                ).format(name=options["name"])
            )
        writing = not (options["check"] or options["dry_run"])
        if writing:
            self._refuse_unwritable(app_label, app_config)

        connection = connections[DEFAULT_DB_ALIAS]
        loader = GraphMigrationLoader(connection)
        loader.check_consistent_history(connection)
        leaf = self._leaf(loader, app_label)
        self._refuse_missing_files(loader, app_label, writing)
        self._refuse_unapplied(loader, leaf, app_label, writing)

        graphids_by_app = self._graphids_by_app(loader)
        graphids = graphids_by_app.get(app_label, set()) | self._requested_graphids(
            options["graphs"], graphids_by_app, app_label
        )
        if not graphids:
            raise CommandError(
                _(
                    "{app_label} has no graph migrations yet, so there is no record of which graphs it owns. To bring a graph under it, run this once per graph, or repeat --graph:\n  python manage.py makegraphmigrations {app_label} --graph <graph id or slug>"
                ).format(app_label=app_label)
            )

        # Replay only this app's leaf, or other apps' graphs join the diff.
        from_state = loader.project_state(nodes=[leaf] if leaf else [])

        with transaction.atomic():
            present = self._lock(graphids)
            for graphid in sorted(graphids - present):
                self._warn(
                    _(
                        "Graph {graphid} belongs to {app_label}'s graph migrations but is not in this database. Graph migrations never delete a graph, because that would delete every resource on it, so this graph is left out."
                    ).format(graphid=graphid, app_label=app_label)
                )
            self._refuse_unpublished(present, writing)

            to_graphs = self._database_graphs(present)
            self.names = labels.from_graphs(to_graphs)
            operations = changes_for_graphs(
                from_state.graphs, to_graphs, self._publication_ids(present)
            )
            self._warn_about_data_the_generator_cannot_convert(
                operations, from_state.graphs, to_graphs
            )
            if not operations:
                if self.verbosity >= 1:
                    self.stdout.write(_("No changes detected."))
                return

            if options["check"]:
                self._describe(operations)
                raise CommandError(
                    _(
                        "This database has graph changes that no graph migration describes yet. To make one, run:\n  python manage.py makegraphmigrations {app_label}"
                    ).format(app_label=app_label)
                )

            if options["dry_run"]:
                self._describe(operations)
                return

            written = self._build_migrations(
                app_label, operations, leaf, options["name"]
            )
            recorder = GraphMigrationRecorder(connection)
            for migration in written:
                if self._is_schema_migration(migration):
                    recorder.record_applied(app_label, migration.name)
            paths = self._write(written)

        self._report(app_label, written, paths, connection)

    def _refuse_unwritable(self, app_label, app_config):
        directory = os.path.realpath(
            os.path.join(app_config.path, *GRAPH_MIGRATIONS_MODULE_NAME.split("."))
        )
        for key in ("purelib", "platlib"):
            installed = os.path.realpath(sysconfig.get_paths()[key])
            if directory.startswith(os.path.join(installed, "")):
                raise CommandError(
                    _(
                        "{app_label} is installed in {installed}, not checked out for development. Make graph migrations in its source checkout."
                    ).format(app_label=app_label, installed=installed)
                )
        existing = directory
        while not os.path.exists(existing):
            existing = os.path.dirname(existing)
        if not os.access(existing, os.W_OK):
            raise CommandError(
                _("Cannot write graph migrations to {directory}.").format(
                    directory=directory
                )
            )

    def _refuse_missing_files(self, loader, app_label, writing):
        missing = sorted(
            name
            for migration_app_label, name in loader.applied_migrations
            if migration_app_label == app_label
            and (migration_app_label, name) not in loader.disk_migrations
        )
        if not missing:
            return
        missing_names = "\n  ".join(missing)
        self._refuse_or_warn(
            _(
                "This database has applied these graph migrations, but their files are not in {app_label}:\n  {missing_names}\nA migration made now would repeat their changes. Restore the files, for example by checking out the branch that has them, then run this command again. To have the new migration carry their changes instead, restore the files and mark them as unapplied with --fake:\n  python manage.py migrategraphs {app_label} <the migration before them> --fake"
            ).format(app_label=app_label, missing_names=missing_names),
            writing,
        )

    def _refuse_unapplied(self, loader, leaf, app_label, writing):
        if leaf is None:
            return
        unapplied = [
            key
            for key in loader.graph.forwards_plan(leaf)
            if key[0] == app_label and key not in loader.applied_migrations
        ]
        if not unapplied:
            return
        self._refuse_or_warn(
            _(
                "This database has not applied these graph migrations:\n  {migrations}\nA migration made now would be built on changes this database does not have. To apply them and then make the migration, run:\n  python manage.py migrategraphs {app_label}\n  python manage.py makegraphmigrations {app_label}"
            ).format(
                migrations="\n  ".join(f"{label}.{name}" for label, name in unapplied),
                app_label=app_label,
            ),
            writing,
        )

    def _graphids_by_app(self, loader):
        graphids_by_app = {}
        for (migration_app_label, _name), migration in loader.disk_migrations.items():
            for operation in migration.operations:
                graphid = getattr(operation, "graphid", None)
                if graphid:
                    graphids_by_app.setdefault(migration_app_label, set()).add(
                        str(graphid)
                    )
        return graphids_by_app

    def _requested_graphids(self, values, graphids_by_app, app_label):
        requested = set()
        for value in values:
            graph = self._resolve(value)
            graphid = str(graph.graphid)
            for other_app_label, graphids in graphids_by_app.items():
                if other_app_label != app_label and graphid in graphids:
                    raise CommandError(
                        _(
                            "Graph {graph} already belongs to {other_app_label}'s graph migrations. To make its migrations there, run:\n  python manage.py makegraphmigrations {other_app_label}"
                        ).format(graph=graph.slug, other_app_label=other_app_label)
                    )
            requested.add(graphid)
        return requested

    def _resolve(self, value):
        try:
            uuid.UUID(value)
        except ValueError:
            graph = models.GraphModel.objects.filter(
                slug=value, source_identifier__isnull=True
            ).first()
        else:
            graph = models.GraphModel.objects.filter(pk=value).first()
        if graph is None:
            raise CommandError(
                _("No graph in this database has the id or slug '{value}'.").format(
                    value=value
                )
            )
        if graph.source_identifier_id:
            source_slug = graph.source_identifier.slug
            raise CommandError(
                _(
                    "Graph {value} is the Graph Designer's draft of graph {source_slug}. Name {source_slug} instead."
                ).format(value=value, source_slug=source_slug)
            )
        if str(graph.graphid) == settings.SYSTEM_SETTINGS_RESOURCE_MODEL_ID:
            raise CommandError(
                _(
                    "The System Settings graph belongs to Arches itself, not to an application."
                )
            )
        return graph

    def _lock(self, graphids):
        return {
            str(graphid)
            for graphid in models.GraphModel.objects.select_for_update()
            .filter(pk__in=graphids, source_identifier__isnull=True)
            .values_list("graphid", flat=True)
        }

    def _refuse_unpublished(self, graphids, writing):
        unpublished = set(
            models.GraphModel.objects.filter(
                pk__in=graphids, has_unpublished_changes=True
            ).values_list("slug", flat=True)
        ) | set(
            models.GraphModel.objects.filter(
                source_identifier_id__in=graphids, has_unpublished_changes=True
            ).values_list("source_identifier__slug", flat=True)
        )
        never_published = set(
            models.GraphModel.objects.filter(
                pk__in=graphids, publication__isnull=True
            ).values_list("slug", flat=True)
        )
        if not unpublished and not never_published:
            return
        lines = [
            f"{slug} has unpublished changes in the Graph Designer"
            for slug in sorted(unpublished)
        ] + [f"{slug} has never been published" for slug in sorted(never_published)]
        self._refuse_or_warn(
            "Graph migrations are made from published graphs, but these have changes "
            "that are not published:\n  "
            + "\n  ".join(lines)
            + "\nPublish them in the Graph Designer, then run this command again.",
            writing,
        )

    def _database_graphs(self, graphids):
        # Same call as `packages -o export_graphs`, so exported baselines diff clean.
        if not graphids:
            return {}
        return {
            str(graph["graphid"]): canonical_graph(graph)
            for graph in ResourceGraphExporter.get_graphs_for_export(
                graphids=sorted(graphids)
            )["graph"]
        }

    def _publication_ids(self, graphids):
        return {
            str(graphid): str(publication_id) if publication_id else None
            for graphid, publication_id in models.GraphModel.objects.filter(
                pk__in=graphids
            ).values_list("graphid", "publication_id")
        }

    def _warn_about_data_the_generator_cannot_convert(
        self, operations, from_graphs, to_graphs
    ):
        for operation in operations:
            if (
                isinstance(operation, AlterNodeGroup)
                and "parentnodegroup_id" in operation.changes
            ):
                self._warn(
                    _(
                        "Nodegroup {nodegroup} is moving to parent nodegroup {parent}. Publishing in the Graph Designer deleted its tiles whose parent tile is not in the new parent nodegroup, and installs that apply this migration will delete them too."
                    ).format(
                        nodegroup=operation.pk,
                        parent=operation.changes["parentnodegroup_id"],
                    )
                )
                continue

            if not isinstance(operation, AlterNode):
                continue
            node = (
                to_graphs.get(str(operation.graphid), {})
                .get("nodes", {})
                .get(str(operation.pk), {})
            )
            name = node.get("alias") or operation.pk

            if "nodegroup_id" in operation.changes:
                new_nodegroup_id = operation.changes["nodegroup_id"]
                self._warn(
                    _(
                        "Node {name} ({node}) is moving to nodegroup {nodegroup}. Values already stored for it stay in the old nodegroup's tiles, where nothing reads them. Moving them means moving values between tiles, which depends on cardinality: write a RunGraphPython migration to do it, or accept that the existing values are stranded."
                    ).format(name=name, node=operation.pk, nodegroup=new_nodegroup_id)
                )

            if "datatype" in operation.changes:
                new_datatype = operation.changes["datatype"]
                self._warn(
                    _(
                        "Node {name} ({node}) is changing datatype to '{datatype}'. Values already stored for it keep the old datatype's format but will be read as the new datatype: write a RunGraphPython migration in the same release to convert them."
                    ).format(name=name, node=operation.pk, datatype=new_datatype)
                )

            if "config" in operation.changes:
                previous_node = (
                    from_graphs.get(str(operation.graphid), {})
                    .get("nodes", {})
                    .get(str(operation.pk), {})
                )
                previous_default = (previous_node.get("config") or {}).get(
                    "defaultValue"
                )
                new_default = (operation.changes["config"] or {}).get("defaultValue")
                if previous_default != new_default:
                    self._warn(
                        _(
                            "Node {name} ({node}) has a new default value. Publishing in the Graph Designer replaced stored values equal to the old default on this database, but installs that apply this migration will keep them: write a RunGraphPython migration if they should change there too."
                        ).format(name=name, node=operation.pk)
                    )

    def _build_migrations(self, app_label, operations, leaf, name):
        # Created graphs get their own migration for load_package sites to record.
        created_graphids = {
            operation.graphid
            for operation in operations
            if isinstance(operation, CreateGraph)
        }
        groups = (
            (
                "schema",
                [
                    operation
                    for operation in operations
                    if operation.scope == "schema"
                    and str(operation.graphid) in created_graphids
                ],
            ),
            (
                "schema",
                [
                    operation
                    for operation in operations
                    if operation.scope == "schema"
                    and str(operation.graphid) not in created_graphids
                ],
            ),
            (
                "data",
                [operation for operation in operations if operation.scope == "data"],
            ),
        )

        if leaf:
            number = MigrationAutodetector.parse_number(leaf[1]) or 0
        else:
            number = 0
        dependency = leaf
        written = []
        for scope, group in groups:
            if not group:
                continue
            number += 1
            migration = self._build(
                app_label, group, dependency, atomic=scope == "schema"
            )
            suffix = name or migration.suggest_name()
            migration.name = f"{number:04d}_{scope}_{suffix}"
            written.append(migration)
            dependency = (app_label, migration.name)
        return written

    def _is_schema_migration(self, migration):
        return all(operation.scope == "schema" for operation in migration.operations)

    def _report(self, app_label, written, paths, connection):
        if self.verbosity < 1:
            return
        for migration, path in zip(written, paths):
            self.stdout.write(f"  {os.path.relpath(path)}")
            for operation in migration.operations:
                self.stdout.write(
                    f"    - {labels.humanize(operation.describe(), self.names)}"
                )
        recorded = [
            migration.name
            for migration in written
            if self._is_schema_migration(migration)
        ]
        if recorded:
            database = connection.settings_dict
            self.stdout.write(
                _(
                    "Recorded {migrations} as applied on {database}@{host}: this database already has their changes."
                ).format(
                    migrations=", ".join(recorded),
                    database=database["NAME"],
                    host=database["HOST"] or "localhost",
                )
            )
        if len(recorded) < len(written):
            self.stdout.write(
                _(
                    "To bring this database's tiles and resources in line with them, run:\n  python manage.py migrategraphs {app_label}"
                ).format(app_label=app_label)
            )

    def _warn(self, message):
        self.stderr.write(self.style.WARNING(message))

    def _refuse_or_warn(self, message, refuse):
        if refuse:
            raise CommandError(message)
        self._warn(message)

    def _leaf(self, loader, app_label):
        leaves = loader.graph.leaf_nodes(app_label)
        if len(leaves) > 1:
            conflicting_names = ", ".join(name for _app_label, name in leaves)
            raise CommandError(
                _(
                    "More than one graph migration is the latest in {app_label} ({conflicting_names}), usually because two branches each added one. Make one depend on the other, then run this command again."
                ).format(app_label=app_label, conflicting_names=conflicting_names)
            )
        return leaves[0] if leaves else None

    def _build(self, app_label, operations, dependency, atomic):
        attributes = {
            "operations": operations,
            "dependencies": [dependency] if dependency else [],
            "initial": dependency is None,
        }
        if not atomic:
            attributes["atomic"] = False
        return type("Migration", (migrations.Migration,), attributes)("", app_label)

    def _write(self, written):
        writers = [GraphMigrationWriter(migration) for migration in written]
        sources = [(writer.path, writer.as_string()) for writer in writers]
        basedir = writers[0].basedir
        os.makedirs(basedir, exist_ok=True)
        init = os.path.join(basedir, "__init__.py")
        # load_disk treats a namespace package as "no migrations".
        if not os.path.exists(init):
            open(init, "w").close()
        written_paths = []
        try:
            for path, source in sources:
                written_paths.append(path)
                with open(path, "w", encoding="utf-8") as destination:
                    destination.write(source)
        except BaseException:
            for path in written_paths:
                if os.path.exists(path):
                    os.remove(path)
            raise
        return written_paths

    def _describe(self, operations):
        self.stdout.write(_("Changes detected:"))
        for operation in operations:
            self.stdout.write(
                f"  - {labels.humanize(operation.describe(), self.names)}"
            )
