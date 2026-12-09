"""
ARCHES - a program developed to inventory and manage immovable cultural heritage.
Copyright (C) 2013 J. Paul Getty Trust and World Monuments Fund
This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.
This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.
You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.
"""

from django.contrib.auth.models import Group, User
from django.test.client import RequestFactory
from guardian.shortcuts import assign_perm

from arches.app.models.models import MapLayer, MapSource
from arches.app.utils.permission_backend import (
    user_can_read_map_layers,
    user_can_write_map_layers,
)
from arches.app.views.base import MapBaseManagerView
from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.permissions.map_layer_permission_tests --settings="tests.test_settings"


class MapLayerPermissionTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        cls.anonymous = User.objects.get(username="anonymous")
        cls.editor = User.objects.create_user(
            username="map_layer_editor", password="Test12345!"
        )
        cls.editor_group = Group.objects.get(name="Resource Editor")
        cls.editor.groups.add(cls.editor_group)

        cls.public_source = MapSource.objects.create(
            name="test-public-source",
            source={"type": "raster", "tiles": ["https://public.test/{z}/{x}/{y}"]},
        )
        cls.private_source = MapSource.objects.create(
            name="test-private-source",
            source={"type": "raster", "tiles": ["https://private.test/{z}/{x}/{y}"]},
        )

        cls.public_layer = MapLayer.objects.create(
            name="Test Public Basemap",
            icon="fa fa-globe",
            isoverlay=False,
            addtomap=False,
            ispublic=True,
            layerdefinitions=[
                {
                    "id": "Test Public Basemap",
                    "type": "raster",
                    "source": "test-public-source",
                }
            ],
        )

        cls.private_layer = MapLayer.objects.create(
            name="Test Private Basemap",
            icon="fa fa-globe",
            isoverlay=False,
            addtomap=False,
            ispublic=False,
            layerdefinitions=[
                {
                    "id": "Test Private Basemap",
                    "type": "raster",
                    "source": "test-private-source",
                }
            ],
        )

    def readable_layer_names(self, user):
        return {map_layer.name for map_layer in user_can_read_map_layers(user)}

    def test_public_layer_visible_to_guest(self):
        self.assertIn(self.public_layer.name, self.readable_layer_names(self.anonymous))

    def test_private_layer_hidden_from_guest(self):
        self.assertNotIn(
            self.private_layer.name, self.readable_layer_names(self.anonymous)
        )

    def test_private_layer_visible_with_read_permissions(self):
        assign_perm("read_maplayer", self.editor_group, self.private_layer)

        self.assertIn(self.private_layer.name, self.readable_layer_names(self.editor))
        self.assertNotIn(
            self.private_layer.name, self.readable_layer_names(self.anonymous)
        )

    def test_user_no_access_hides_layer(self):
        assign_perm("no_access_to_maplayer", self.editor, self.public_layer)

        self.assertNotIn(self.public_layer.name, self.readable_layer_names(self.editor))

    def test_user_no_access_hides_layer_from_write(self):
        assign_perm("write_maplayer", self.editor_group, self.public_layer)
        writable_layer_names = {
            map_layer.name for map_layer in user_can_write_map_layers(self.editor)
        }
        self.assertIn(self.public_layer.name, writable_layer_names)

        assign_perm("no_access_to_maplayer", self.editor, self.public_layer)
        writable_layer_names = {
            map_layer.name for map_layer in user_can_write_map_layers(self.editor)
        }
        self.assertNotIn(self.public_layer.name, writable_layer_names)

    def test_group_no_access_overrides_other_group_read(self):
        # most restrictive group permission wins
        restricted_group = Group.objects.create(name="Map Layer Restricted")
        self.editor.groups.add(restricted_group)
        assign_perm("read_maplayer", self.editor_group, self.private_layer)
        assign_perm("no_access_to_maplayer", restricted_group, self.private_layer)

        self.assertNotIn(
            self.private_layer.name, self.readable_layer_names(self.editor)
        )

    def test_user_read_overrides_group_no_access(self):
        # permissions assigned directly to a user take precedence over group permissions
        assign_perm("no_access_to_maplayer", self.editor_group, self.public_layer)
        self.assertNotIn(self.public_layer.name, self.readable_layer_names(self.editor))

        assign_perm("read_maplayer", self.editor, self.public_layer)
        self.assertIn(self.public_layer.name, self.readable_layer_names(self.editor))

    def test_private_default_basemap_permissions(self):
        # a basemap with ispublic false perms should be hidden even if default basemap
        self.private_layer.addtomap = True
        self.private_layer.save()

        self.assertNotIn(
            self.private_layer.name, self.readable_layer_names(self.anonymous)
        )

    def test_context_map_sources_match_layer_permissions(self):
        assign_perm("read_maplayer", self.editor_group, self.private_layer)

        cases = [
            (self.anonymous, False),
            (self.editor, True),
        ]

        for user, can_see_private_source in cases:
            with self.subTest(user=user.username):
                request = RequestFactory().get("/")
                request.user = user

                view = MapBaseManagerView()
                view.setup(request)

                context = view.get_context_data()
                source_names = {
                    map_source.name for map_source in context["map_sources"]
                }

                self.assertIn(self.public_source.name, source_names)
                self.assertEqual(
                    self.private_source.name in source_names, can_see_private_source
                )

    def test_context_includes_map_source_unused_by_layer(self):
        # e.g. source used in related resources map card
        MapSource.objects.create(
            name="related-resources-source",
            source={"type": "geojson", "data": "/geojson?nodeid=test"},
        )

        request = RequestFactory().get("/")
        request.user = self.anonymous

        view = MapBaseManagerView()
        view.setup(request)

        context = view.get_context_data()
        source_names = {map_source.name for map_source in context["map_sources"]}

        self.assertIn("related-resources-source", source_names)
