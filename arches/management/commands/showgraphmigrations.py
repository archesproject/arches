"""Show which graph migrations are applied."""

from itertools import groupby

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.utils.translation import gettext as _

from arches.db.graph_migrations.loader import GraphMigrationLoader


class Command(BaseCommand):
    @property
    def help(self):
        return _("Shows all graph migrations for Arches applications.")

    def add_arguments(self, parser):
        parser.add_argument("app_label", nargs="*", help=_("App labels to limit to."))
        parser.add_argument(
            "--database",
            default=DEFAULT_DB_ALIAS,
            help=_("Database to inspect. Defaults to the 'default' database."),
        )
        formats = parser.add_mutually_exclusive_group()
        formats.add_argument(
            "--list", "-l", action="store_const", dest="format", const="list"
        )
        formats.add_argument(
            "--plan", "-p", action="store_const", dest="format", const="plan"
        )
        parser.set_defaults(format="list")

    def handle(self, *args, **options):
        self.verbosity = options["verbosity"]
        connection = connections[options["database"]]
        loader = GraphMigrationLoader(connection)

        app_labels = options["app_label"]
        for app_label in app_labels:
            if app_label not in loader.migrated_apps:
                raise CommandError(
                    _("App '{app_label}' does not have graph migrations.").format(
                        app_label=app_label
                    )
                )

        if options["format"] == "plan":
            self._show_plan(loader, app_labels)
        else:
            self._show_list(loader, app_labels)

    def _show_list(self, loader, app_labels):
        applied = loader.applied_migrations
        missing_files = {
            node
            for node in applied
            if node not in loader.graph.nodes and node[0] in loader.migrated_apps
        }
        nodes = sorted(set(loader.graph.nodes) | missing_files)
        if app_labels:
            nodes = [node for node in nodes if node[0] in app_labels]
        if not nodes:
            self.stdout.write(_("(no graph migrations found)"))
            return
        for app_label, group in groupby(nodes, key=lambda node: node[0]):
            self.stdout.write(app_label, self.style.MIGRATE_LABEL)
            for node in group:
                if node in missing_files:
                    line = _(
                        " [X] {name} (applied here, but its file is missing)"
                    ).format(name=node[1])
                elif node in applied:
                    line = f" [X] {node[1]}"
                else:
                    line = f" [ ] {node[1]}"
                if self.verbosity >= 2 and node in applied:
                    record = applied[node]
                    if getattr(record, "applied", None):
                        line += _(" (applied at {date})").format(
                            date=f"{record.applied:%Y-%m-%d %H:%M:%S}"
                        )
                self.stdout.write(line)

    def _show_plan(self, loader, app_labels):
        applied = loader.applied_migrations
        seen, plan = set(), []
        for target in loader.graph.leaf_nodes():
            for node in loader.graph.forwards_plan(target):
                if node not in seen:
                    seen.add(node)
                    plan.append(node)
        if app_labels:
            plan = [node for node in plan if node[0] in app_labels]
        if not plan:
            self.stdout.write(_("(no graph migrations found)"))
            return
        for node in plan:
            marker = "[X]" if node in applied else "[ ]"
            self.stdout.write(f"{marker}  {node[0]}.{node[1]}")
