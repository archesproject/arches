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

    def test_legacy_application_paths(self):
        from django.conf import settings

        from arches.extensions.compat import (
            MOVED_MODULES,
            check_legacy_application_paths,
        )

        legacy, current = next(iter(MOVED_MODULES.items()))

        # Patch the value rather than use override_settings, which would
        # repopulate the app registry for a check that only reads the setting.
        with mock.patch.object(settings, "INSTALLED_APPS", ["arches", current]):
            with self.subTest(installed_app=current):
                self.assertEqual(check_legacy_application_paths(None), [])

        with mock.patch.object(settings, "INSTALLED_APPS", ["arches", legacy]):
            warnings = check_legacy_application_paths(None)
            with self.subTest(installed_app=legacy, attribute="id"):
                self.assertEqual([w.id for w in warnings], ["arches.W005"])
            with self.subTest(installed_app=legacy, attribute="obj"):
                self.assertEqual([w.obj for w in warnings], [legacy])

    def test_check_ids_are_unique(self):
        """Each arches.* system check ID must be defined in only one place, so
        silencing one check never silences an unrelated one."""
        import re
        from collections import Counter
        from pathlib import Path

        import arches

        pattern = re.compile(r"""id=["'](arches\.[EW]\d{3})["']""")
        ids = Counter(
            check_id
            for path in Path(arches.__file__).parent.rglob("*.py")
            for check_id in pattern.findall(path.read_text(encoding="utf-8"))
        )
        duplicates = sorted(check_id for check_id, n in ids.items() if n > 1)
        self.assertEqual(duplicates, [])
