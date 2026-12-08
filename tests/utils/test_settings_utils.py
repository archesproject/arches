import warnings

from django.test import SimpleTestCase

from arches.settings_utils import StaticFilesFinderNodeModules, build_staticfiles_dirs


class StaticFilesConfigTests(SimpleTestCase):
    def test_node_modules_not_a_static_dir(self):
        dirs = build_staticfiles_dirs(
            app_root="/tmp/app", additional_directories=["/x"]
        )
        self.assertEqual(dirs, ("/x", "/tmp/app/media/build", "/tmp/app/media"))

    def test_node_modules_finder_not_in_default_finders(self):
        from django.conf import settings

        self.assertNotIn(
            "arches.settings_utils.StaticFilesFinderNodeModules",
            settings.STATICFILES_FINDERS,
        )

    def test_node_modules_finder_is_deprecated(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            StaticFilesFinderNodeModules()
        self.assertTrue(any(issubclass(w.category, DeprecationWarning) for w in caught))
