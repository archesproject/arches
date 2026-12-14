"""Applied-state ledger for graph migrations, shaped like django_migrations."""

from django.apps.registry import Apps
from django.db import models
from django.db.migrations.recorder import MigrationRecorder
from django.utils.functional import classproperty
from django.utils.timezone import now
from django.utils.translation import gettext as _


class GraphMigrationRecorder(MigrationRecorder):
    # Redeclared so the cache is not inherited from MigrationRecorder.
    _migration_class = None

    @classproperty
    def Migration(cls):
        if cls._migration_class is None:

            class Migration(models.Model):
                app = models.CharField(max_length=255)
                name = models.CharField(max_length=255)
                applied = models.DateTimeField(default=now)

                class Meta:
                    apps = Apps()
                    app_label = "graph_migrations"
                    db_table = "arches_graph_migrations"

                def __str__(self):
                    return _("Graph migration {name} for {app}").format(
                        name=self.name, app=self.app
                    )

            cls._migration_class = Migration
        return cls._migration_class
