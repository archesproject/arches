from django.utils.translation import gettext_noop as _noop

from arches.app.models import models
from arches.db.graph_migrations.operations.base import (
    _AlterRowOperation,
    _CreateRowOperation,
    _DeleteRowOperation,
)


class CreateCardXNodeXWidget(_CreateRowOperation):
    model = models.CardXNodeXWidget
    verbose_name = _noop("widget")


class AlterCardXNodeXWidget(_AlterRowOperation):
    model = models.CardXNodeXWidget
    verbose_name = _noop("widget")


class DeleteCardXNodeXWidget(_DeleteRowOperation):
    model = models.CardXNodeXWidget
    verbose_name = _noop("widget")
