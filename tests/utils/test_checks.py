from importlib.metadata import PackageNotFoundError
from unittest import mock

from django.apps import apps
from django.core.checks import Tags
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import SimpleTestCase, override_settings

# these tests can be run from the command line via
# python manage.py test tests.utils.test_checks.SystemCheckTests --settings="tests.test_settings"


def raise_package_not_found_error(name):
    raise PackageNotFoundError


class SystemCheckTests(SimpleTestCase):
    @override_settings(DEBUG=False)
    def test_compatibility(self):
        """Patch core arches to be an "arches application" so we can check
        its range of compatible arches version, which it won't have.
        """

        core_arches_appconfig = apps.get_app_config("arches")
        core_arches_appconfig.is_arches_application = True
        self.addCleanup(setattr, core_arches_appconfig, "is_arches_application", False)

        # Test something pip-installed.
        with self.assertRaisesMessage(
            SystemCheckError,
            "Arches requirement is invalid, missing, or given by a URL.",
        ):
            call_command("check", tag=[Tags.compatibility])

        # Mock having to go to the pyproject.toml
        with mock.patch("arches.apps.requires", raise_package_not_found_error):
            with self.assertRaisesMessage(
                SystemCheckError,
                "Arches requirement is invalid, missing, or given by a URL.",
            ):
                call_command("check", tag=[Tags.compatibility])

        # Mock an incompatible version requirement.
        with mock.patch(
            "arches.apps.requires",
            lambda app_name: ["arches-for-x==0.0.1", "arches==1.0.1"],
        ):
            with self.assertRaisesMessage(SystemCheckError, "arches==1.0.1"):
                call_command("check", tag=[Tags.compatibility])

    @override_settings(DEBUG=False)
    def test_prerelease_version_compatibility(self):
        """Pre-release arches versions should satisfy pre-release lower-bound
        requirements, but not stable requirements.

        Regression test for https://github.com/archesproject/arches/pull/12633.
        Previously, Version.coerce("8.1.0a10") silently dropped the pre-release
        suffix and compared as the stable "8.1.0", causing a false positive when
        checking against a stable lower bound like ">=8.1.0".
        """
        core_arches_appconfig = apps.get_app_config("arches")
        core_arches_appconfig.is_arches_application = True
        self.addCleanup(setattr, core_arches_appconfig, "is_arches_application", False)

        with mock.patch("arches.apps.__version__", "8.1.0a10"):
            # 8.1.0a10 satisfies >=8.1.0a6 and >=8.1.0a9 — no error expected.
            with mock.patch("arches.apps.requires", lambda _: ["arches>=8.1.0a6"]):
                call_command("check", tag=[Tags.compatibility])

            with mock.patch("arches.apps.requires", lambda _: ["arches>=8.1.0a9"]):
                call_command("check", tag=[Tags.compatibility])

            # 8.1.0a10 does NOT satisfy >=8.1.0 (stable) — error expected.
            # With the old semantic_version + coerce approach this incorrectly passed.
            with mock.patch("arches.apps.requires", lambda _: ["arches>=8.1.0"]):
                with self.assertRaisesMessage(SystemCheckError, "arches>=8.1.0"):
                    call_command("check", tag=[Tags.compatibility])

    def test_mapbox_api_key_deprecated(self):
        from arches.apps import warn_mapbox_api_key_deprecated

        with override_settings(MAPBOX_API_KEY=""):
            self.assertEqual(warn_mapbox_api_key_deprecated(None), [])

        with override_settings(MAPBOX_API_KEY="pk.test"):
            warnings = warn_mapbox_api_key_deprecated(None)
            self.assertEqual([w.id for w in warnings], ["arches.W004"])

    def test_missing_vendor_static_files(self):
        from arches.apps import warn_missing_vendor_static_files

        stats = "arches.apps.os.path.exists"
        find = "django.contrib.staticfiles.finders.find"
        with mock.patch(stats, return_value=False), mock.patch(find, return_value=None):
            self.assertEqual(warn_missing_vendor_static_files(None), [])
        with mock.patch(stats, return_value=True), mock.patch(find, return_value="x"):
            self.assertEqual(warn_missing_vendor_static_files(None), [])
        with mock.patch(stats, return_value=True), mock.patch(find, return_value=None):
            warnings = warn_missing_vendor_static_files(None)
            self.assertEqual([w.id for w in warnings], ["arches.W005"])
