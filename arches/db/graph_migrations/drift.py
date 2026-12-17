"""Where a database sits in a plan of graph migrations, and what would break.
Rows are checked for presence only; field-level comparison would need a three-way
merge and would misreport i18n fields.
"""

import collections

from django.core.exceptions import FieldDoesNotExist
from django.utils.translation import gettext as _, ngettext

from arches.app.models import models
from arches.db.graph_migrations.operations.base import (
    _AlterRowOperation,
    _CreateRowOperation,
    _DeleteRowOperation,
)
from arches.db.graph_migrations.operations.graph import CreateGraph, PublishGraph
from arches.db.graph_migrations.operations.nodegroup import CreateNodeGroup
from arches.db.graph_migrations.operations.tile import (
    DeleteMisparentedTiles,
    DeleteTilesForNodeGroup,
    RemoveNodeFromTiles,
)
from arches.db.graph_migrations.state import COLLECTIONS

GRAPH_ROW_MODELS = {entry[2] for entry in COLLECTIONS} | {models.GraphModel}

# kind: "present", "missing", "reference", "destructive", "orphans" or "unrestored".
Problem = collections.namedtuple("Problem", "kind message")

# position: how many migrations the database already has, or None.
Fit = collections.namedtuple("Fit", "position problems ambiguous")


def fit(migrations, using):
    """Where this database sits in one app's forward plan, in plan order."""
    transitions = [_transitions(migration) for migration in migrations]
    existing = _existing(
        {key for rows in transitions for key, _before, _after in rows}, using
    )
    earliest = _earliest_position(migrations, using)
    consistent = [
        position
        for position in range(earliest, len(migrations) + 1)
        if not _mismatches(transitions, existing, position)
    ]
    if not consistent:
        return Fit(
            None,
            [
                _mismatch_problem(migrations[index], model, primary_key, expected)
                for index, (model, primary_key), expected in _mismatches(
                    transitions, existing, earliest
                )
            ],
            [],
        )
    if _recreated(transitions[consistent[0] : consistent[-1]]):
        return Fit(consistent[0], [], consistent)
    return Fit(consistent[0], [], [])


def missing_references(plan, using):
    """Rows outside the graph (ontologies, widgets, ...) that the plan points at
    but the database lacks."""
    wanted = collections.defaultdict(dict)
    for migration, backwards in plan:
        if backwards:
            continue
        for operation in migration.operations:
            for model, primary_key in _references(operation):
                wanted[model].setdefault(primary_key, migration)

    found = []
    for model, users in wanted.items():
        present = {
            str(primary_key)
            for primary_key in model.objects.using(using)
            .filter(pk__in=users)
            .values_list("pk", flat=True)
        }
        for primary_key in sorted(set(users) - present):
            migration = users[primary_key]
            found.append(
                Problem(
                    "reference",
                    _("{model} {key}, used by {migration}").format(
                        model=model.__name__,
                        key=primary_key,
                        migration=f"{migration.app_label}.{migration.name}",
                    ),
                )
            )
    return found


def reverse_problems(plan, using):
    """What unapplying the plan would destroy or leave unrestored."""
    found = []
    for migration, backwards in plan:
        if not backwards:
            continue
        label = f"{migration.app_label}.{migration.name}"
        for operation in migration.operations:
            if isinstance(operation, CreateGraph) and operation.has_resources(using):
                found.append(
                    Problem(
                        "destructive",
                        _("{migration}: graph {graph} has resources").format(
                            migration=label, graph=operation.graphid
                        ),
                    )
                )
            elif isinstance(operation, CreateNodeGroup):
                tile_count = (
                    models.TileModel.objects.using(using)
                    .filter(nodegroup_id=operation._pk)
                    .count()
                )
                if tile_count:
                    found.append(
                        Problem(
                            "orphans",
                            ngettext(
                                "{migration}: nodegroup {nodegroup} has {count} tile",
                                "{migration}: nodegroup {nodegroup} has {count} tiles",
                                tile_count,
                            ).format(
                                migration=label,
                                nodegroup=operation._pk,
                                count=tile_count,
                            ),
                        )
                    )
            elif isinstance(operation, DeleteMisparentedTiles):
                found.append(
                    Problem(
                        "unrestored",
                        _(
                            "{migration}: {operation}. Its remaining tiles have parents in "
                            "the new parent nodegroup, so they will not fit once it moves back"
                        ).format(migration=label, operation=operation.describe()),
                    )
                )
            elif isinstance(operation, (DeleteTilesForNodeGroup, RemoveNodeFromTiles)):
                found.append(Problem("unrestored", f"{label}: {operation.describe()}"))
    return found


def _transitions(migration):
    rows = []
    for operation in migration.operations:
        if isinstance(operation, CreateGraph):
            rows.append(((models.GraphModel, operation.graphid), False, True))
        elif isinstance(operation, _CreateRowOperation):
            rows.append(((operation.model, operation._pk), False, True))
        elif isinstance(operation, _DeleteRowOperation):
            rows.append(((operation.model, operation._pk), True, False))
        elif isinstance(operation, _AlterRowOperation):
            rows.append(((operation.model, operation._pk), True, True))
    return rows


def _existing(keys, using):
    primary_keys_by_model = collections.defaultdict(set)
    for model, primary_key in keys:
        primary_keys_by_model[model].add(primary_key)
    existing = set()
    for model, primary_keys in primary_keys_by_model.items():
        existing.update(
            (model, str(primary_key))
            for primary_key in model.objects.using(using)
            .filter(pk__in=primary_keys)
            .values_list("pk", flat=True)
        )
    return existing


def _earliest_position(migrations, using):
    # A missing publication proves nothing: a faked history has its own.
    earliest = 0
    for index, migration in enumerate(migrations):
        published = [
            operation.publication_id
            for operation in migration.operations
            if isinstance(operation, PublishGraph) and not operation.updates_in_place
        ]
        if (
            published
            and models.GraphXPublishedGraph.objects.using(using)
            .filter(pk__in=published)
            .exists()
        ):
            earliest = index + 1
    return earliest


def _mismatches(transitions, existing, position):
    expected = {}
    for index, rows in enumerate(transitions):
        for key, before, after in rows:
            if index < position:
                expected[key] = (index, after)
            elif key not in expected:
                expected[key] = (index, before)
    return [
        (index, key, present)
        for key, (index, present) in expected.items()
        if present != (key in existing)
    ]


def _recreated(transitions):
    deleted, recreated = set(), set()
    for rows in transitions:
        for key, before, after in rows:
            if before and not after:
                deleted.add(key)
            elif after and not before and key in deleted:
                recreated.add(key)
    return recreated


def _mismatch_problem(migration, model, primary_key, expected):
    label = f"{migration.app_label}.{migration.name}"
    if expected:
        return Problem(
            "missing",
            _("{migration}: {model} {key} is missing").format(
                migration=label, model=model.__name__, key=primary_key
            ),
        )
    return Problem(
        "present",
        _("{migration}: {model} {key} is already here").format(
            migration=label, model=model.__name__, key=primary_key
        ),
    )


def _references(operation):
    model = getattr(operation, "model", None)
    values = getattr(operation, "fields", None) or getattr(operation, "changes", None)
    if model is None or not values:
        return
    for name, value in values.items():
        if value is None or not name.endswith("_id"):
            continue
        try:
            field = model._meta.get_field(name[: -len("_id")])
        except FieldDoesNotExist:
            continue
        if not field.is_relation or field.related_model in GRAPH_ROW_MODELS:
            continue
        yield field.related_model, str(value)
