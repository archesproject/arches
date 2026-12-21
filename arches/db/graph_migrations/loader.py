"""MigrationLoader for graph migrations. build_graph() and
check_consistent_history() are overridden because Django hardcodes its own
recorder and graph in them.
"""

from django.apps import apps
from django.db.migrations.exceptions import (
    InconsistentMigrationHistory,
    NodeNotFoundError,
)
from django.db.migrations.loader import MigrationLoader
from django.utils.translation import gettext as _

from arches.db.graph_migrations.graph import GraphMigrationGraph
from arches.db.graph_migrations.recorder import GraphMigrationRecorder

# load_disk only tolerates a missing module whose path contains "migrations".
GRAPH_MIGRATIONS_MODULE_NAME = "migrations.graph_migrations"


class GraphMigrationLoader(MigrationLoader):
    recorder_class = GraphMigrationRecorder
    graph_class = GraphMigrationGraph

    @classmethod
    def migrations_module(cls, app_label):
        app_config = apps.get_app_config(app_label)
        if not getattr(app_config, "is_arches_application", False):
            return None, False
        return f"{app_config.name}.{GRAPH_MIGRATIONS_MODULE_NAME}", False

    def build_graph(self):
        self.load_disk()
        if self.connection is None:
            self.applied_migrations = {}
        else:
            recorder = self.recorder_class(self.connection)
            self.applied_migrations = recorder.applied_migrations()
        self.graph = self.graph_class()
        self.replacements = {}
        for key, migration in self.disk_migrations.items():
            self.graph.add_node(key, migration)
            if migration.replaces:
                self.replacements[key] = migration
        for key, migration in self.disk_migrations.items():
            self.add_internal_dependencies(key, migration)
        for key, migration in self.disk_migrations.items():
            self.add_external_dependencies(key, migration)
        if self.replace_migrations:
            self.replacements_progress = {}
            for migration_key in self.replacements.keys():
                self.replace_migration(migration_key)
        try:
            self.graph.validate_consistency()
        except NodeNotFoundError as node_not_found_error:
            reverse_replacements = {}
            for key, migration in self.replacements.items():
                for replaced in migration.replaces:
                    reverse_replacements.setdefault(replaced, set()).add(key)
            if node_not_found_error.node in reverse_replacements:
                candidates = reverse_replacements[node_not_found_error.node]
                is_replaced = any(
                    candidate in self.graph.nodes for candidate in candidates
                )
                if not is_replaced:
                    tries = ", ".join(f"{app}.{name}" for app, name in candidates)
                    missing_app_label, missing_name = node_not_found_error.node
                    raise NodeNotFoundError(
                        _(
                            "Graph migration {origin} depends on nonexistent node ('{app_label}', '{name}'). Tried [{tries}]."
                        ).format(
                            origin=node_not_found_error.origin,
                            app_label=missing_app_label,
                            name=missing_name,
                            tries=tries,
                        ),
                        node_not_found_error.node,
                    ) from node_not_found_error
            raise
        self.graph.ensure_not_cyclic()

    def check_consistent_history(self, connection):
        recorder = self.recorder_class(connection)
        applied = recorder.applied_migrations()
        for migration in applied:
            if migration not in self.graph.nodes:
                continue
            for parent in self.graph.node_map[migration].parents:
                if parent not in applied:
                    if self.all_replaced_applied(parent.key, applied):
                        continue
                    raise InconsistentMigrationHistory(
                        _(
                            "Graph migration {migration} is applied before its dependency {parent} on database '{database}'."
                        ).format(
                            migration=f"{migration[0]}.{migration[1]}",
                            parent=f"{parent[0]}.{parent[1]}",
                            database=connection.alias,
                        )
                    )
