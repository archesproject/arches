import warnings

from django.test import SimpleTestCase

from arches.settings_utils import (
    NODE_MODULES_STATIC_PATHS,
    StaticFilesFinderNodeModules,
    build_staticfiles_dirs,
)


class StaticFilesConfigTests(SimpleTestCase):
    def test_only_allowlisted_node_modules_paths_are_static_dirs(self):
        dirs = build_staticfiles_dirs(app_root="/tmp/app/proj")
        self.assertEqual(dirs[:2], ("/tmp/app/proj/media/build", "/tmp/app/proj/media"))
        self.assertEqual(
            dirs[2:],
            tuple(
                (f"node_modules/{path}", f"/tmp/app/node_modules/{path}")
                for path in NODE_MODULES_STATIC_PATHS
            ),
        )

    def test_node_modules_finder_is_deprecated(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            StaticFilesFinderNodeModules()
        self.assertTrue(any(issubclass(w.category, DeprecationWarning) for w in caught))
