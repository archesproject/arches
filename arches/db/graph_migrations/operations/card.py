from django.utils.translation import gettext_noop as _noop

from arches.app.models import models
from arches.db.graph_migrations.operations.base import (
    _AlterRowOperation,
    _CreateRowOperation,
    _DeleteRowOperation,
)


class CreateCard(_CreateRowOperation):
    model = models.CardModel
    verbose_name = _noop("card")


class AlterCard(_AlterRowOperation):
    model = models.CardModel
    verbose_name = _noop("card")


class DeleteCard(_DeleteRowOperation):
    model = models.CardModel
    verbose_name = _noop("card")
