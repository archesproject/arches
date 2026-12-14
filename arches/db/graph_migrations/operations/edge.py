from django.utils.translation import gettext_noop as _noop

from arches.app.models import models
from arches.db.graph_migrations.operations.base import (
    _AlterRowOperation,
    _CreateRowOperation,
    _DeleteRowOperation,
)


class CreateEdge(_CreateRowOperation):
    model = models.Edge
    verbose_name = _noop("edge")


class AlterEdge(_AlterRowOperation):
    model = models.Edge
    verbose_name = _noop("edge")


class DeleteEdge(_DeleteRowOperation):
    model = models.Edge
    verbose_name = _noop("edge")
