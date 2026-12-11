import json
import os
from tempfile import TemporaryDirectory
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from arches.app.models.system_settings import settings

# these tests can be run from the command line via
# python manage.py test tests.views.api.test_i18n --settings="tests.test_settings"


class FrontendI18NDataTests(TestCase):
    def write_translations(self, root_directory, translations):
        locale_directory = os.path.join(root_directory, "locale")
        os.makedirs(locale_directory)
        with open(os.path.join(locale_directory, "en.json"), "w") as file:
            json.dump({"en": translations}, file)

    def test_project_overrides_applications_which_override_core(self):
        with TemporaryDirectory() as temporary_directory:
            core_root = os.path.join(temporary_directory, "core")
            application_root = os.path.join(temporary_directory, "application")
            project_root = os.path.join(temporary_directory, "project")
            self.write_translations(
                core_root,
                {"Save": "core save", "Cancel": "core cancel", "Close": "core close"},
            )
            self.write_translations(
                application_root,
                {"Save": "application save", "Cancel": "application cancel"},
            )
            self.write_translations(project_root, {"Save": "project save"})

            with (
                mock.patch.multiple(
                    settings, ROOT_DIR=core_root, APP_ROOT=project_root
                ),
                mock.patch(
                    "arches.app.views.api.i18n.list_arches_app_paths",
                    return_value=[application_root],
                ),
            ):
                response = self.client.get(reverse("get_frontend_i18n_data"))

        self.assertEqual(
            response.json()["translations"]["en"],
            {
                "Save": "project save",
                "Cancel": "application cancel",
                "Close": "core close",
            },
        )
