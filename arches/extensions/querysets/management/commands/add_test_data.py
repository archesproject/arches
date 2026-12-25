from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.translation import gettext as _

from arches.extensions.querysets.utils.tests import GraphTestCase


class Command(BaseCommand):
    def handle(self, *args, **options):
        self.stdout.write(_("Creating test data..."))
        with transaction.atomic():
            GraphTestCase.setUpTestData()
        self.stdout.write(_("Finished!"))
