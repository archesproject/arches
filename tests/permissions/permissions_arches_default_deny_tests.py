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

from unittest.mock import MagicMock, Mock, patch
from django.contrib.auth.models import AnonymousUser
from tests.permissions.base_permissions_framework_test import (
    ArchesPermissionFrameworkTestCase,
)
from arches.app.models.models import Node, ResourceInstance, TileModel
from arches.app.search.mappings import RESOURCES_INDEX
from arches.app.search.search_engine_factory import SearchEngineFactory
from arches.app.permissions.arches_default_deny import (
    ArchesDefaultDenyPermissionFramework,
)

# these tests can be run from the command line via
# python manage.py test tests.permissions.permissions_arches_default_deny_tests --settings="tests.test_settings"


class ArchesDefaultDenyPermissionTests(ArchesPermissionFrameworkTestCase):
    FRAMEWORK = ArchesDefaultDenyPermissionFramework

    def test_default_permissions(self):
        default_permissions = MagicMock()
        default_permissions.PERMISSION_DEFAULTS = {
            "330802c5-95bd-11e8-b7ac-acde48001122": [
                {
                    "id": self.group.id,
                    "type": "group",
                    "permissions": ["view_resourceinstance"],
                },
            ]
        }

        with patch(
            "arches.app.permissions.arches_permission_base.settings",
            default_permissions,
        ):
            with patch(
                "arches.app.permissions.arches_default_deny.settings",
                default_permissions,
            ):
                default_permission = self.framework.user_can_read_resource(
                    self.user, self.resource_instance_id
                )

                # implicit permission is true here, because we've specified that the user has view_resourceinstance on this
                # type of resource
                self.assertTrue(default_permission)

    def test_user_cannot_view_without_permission(self):
        """
        Tests if a user is _not_ allowed to view a resource with implicit permissions but is with explicit permissions, provided
        that 'view_resourceinstance' is assigned.
        """

        implicit_permission = self.framework.user_can_read_resource(
            self.user, self.resource_instance_id
        )
        self.framework.assign_perm("change_resourceinstance", self.group, self.resource)
        can_access_without_view_permission = self.framework.user_can_read_resource(
            self.user, self.resource_instance_id
        )
        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)
        can_access_with_view_permission = self.framework.user_can_read_resource(
            self.user, self.resource_instance_id
        )
        self.assertFalse(implicit_permission)
        self.assertFalse(can_access_without_view_permission)
        self.assertTrue(can_access_with_view_permission)

    def test_principal_user_is_among_allowed_instances(self):
        search_engine = SearchEngineFactory().create()
        ResourceInstance.objects.filter(pk=self.resource_instance_id).update(
            principaluser=self.user
        )
        self.resource.refresh_from_db()
        self.resource.index()
        search_engine.refresh(index=RESOURCES_INDEX)

        _is_exclusive, allowed_instances = self.framework.get_filtered_instances(
            self.user, search_engine
        )

        self.assertIn(self.resource_instance_id, allowed_instances)

    def test_user_has_resource_model_permissions(self):
        """
        Tests that a user cannot access an instance if they have no access to any nodegroup.

        """

        nodes = Node.objects.filter(graph_id=self.resource.graph_id)
        for node in nodes:
            if node.nodegroup:
                self.framework.assign_perm(
                    "no_access_to_nodegroup", self.group, node.nodegroup
                )
        hasperms = self.framework.user_has_resource_model_permissions(
            self.user, ["models.read_nodegroup"], self.resource
        )
        self.assertFalse(hasperms)

    def test_get_search_ui_permissions(self):

        with patch.object(
            self.framework,
            "get_resource_types_by_perm",
            Mock(return_value=["330802c5-95bd-11e8-b7ac-acde48001122"]),
        ):
            with patch.object(
                self.framework, "get_editable_resource_types", Mock(return_value=[""])
            ):
                user_mock = Mock()
                user_mock.is_superuser = False
                result = self.framework.get_search_ui_permissions(
                    user_mock,
                    {
                        "_source": {
                            "permissions": {
                                "groups_read": [self.group.id],
                                "groups_edit": [],
                            }
                        }
                    },
                    [self.group.id],
                )
                self.assertTrue(result["can_read"])
                self.assertFalse(result["can_edit"])

    def test_filter_resource_queryset_requires_group_grant(self):
        """
        A resource is excluded from a filtered queryset until the user's
        group is explicitly granted view_resourceinstance, then included.
        """
        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)

        filtered_before_grant = self.framework.filter_resource_queryset(
            self.user, queryset
        )
        self.assertNotIn(
            self.resource.resourceinstanceid,
            filtered_before_grant.values_list("resourceinstanceid", flat=True),
        )

        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)

        filtered_after_grant = self.framework.filter_resource_queryset(
            self.user, queryset
        )
        self.assertIn(
            self.resource.resourceinstanceid,
            filtered_after_grant.values_list("resourceinstanceid", flat=True),
        )

    def test_filter_resource_queryset_excludes_other_resources(self):
        """
        Granting access to one resource must not leak access to other,
        ungranted resources present in the same queryset.
        """
        other_resource = (
            ResourceInstance.objects.filter(graph_id=self.data_type_graphid)
            .exclude(resourceinstanceid=self.resource.resourceinstanceid)
            .first()
        )
        self.assertIsNotNone(other_resource)

        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)

        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)
        filtered = self.framework.filter_resource_queryset(self.user, queryset)
        filtered_ids = set(filtered.values_list("resourceinstanceid", flat=True))

        self.assertIn(self.resource.resourceinstanceid, filtered_ids)
        self.assertNotIn(other_resource.resourceinstanceid, filtered_ids)

    def test_filter_resource_queryset_owner_bypass(self):
        """
        The resource owner (principaluser) can see their resource even
        without an explicit group/user grant.
        """
        ResourceInstance.objects.filter(
            resourceinstanceid=self.resource.resourceinstanceid
        ).update(principaluser_id=self.user.id)

        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)
        filtered = self.framework.filter_resource_queryset(self.user, queryset)

        self.assertIn(
            self.resource.resourceinstanceid,
            filtered.values_list("resourceinstanceid", flat=True),
        )

    def test_granted_ids_list_a_twice_granted_resource_once_and_leave_out_owned_ones(
        self,
    ):
        owned_resource_id = (
            ResourceInstance.objects.exclude(pk=self.resource_instance_id)
            .values_list("pk", flat=True)
            .first()
        )
        ResourceInstance.objects.filter(pk=owned_resource_id).update(
            principaluser_id=self.user.id
        )
        self.framework.assign_perm("view_resourceinstance", self.user, self.resource)
        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)

        granted = self.framework.get_granted_resourceinstance_ids(self.user)

        self.assertEqual(
            [str(row["resourceinstanceid"]) for row in granted],
            [self.resource_instance_id],
        )

    def test_filter_resource_queryset_includes_user_grant(self):
        self.framework.assign_perm("view_resourceinstance", self.user, self.resource)

        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)
        filtered = self.framework.filter_resource_queryset(self.user, queryset)

        self.assertEqual(
            list(filtered.values_list("resourceinstanceid", flat=True)),
            [self.resource.resourceinstanceid],
        )

    def test_filter_resource_queryset_by_resourceinstance_field(self):
        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)
        tiles = TileModel.objects.filter(
            resourceinstance__graph_id=self.data_type_graphid
        )
        granted_tiles = tiles.filter(
            resourceinstance_id=self.resource.resourceinstanceid
        )
        self.assertTrue(granted_tiles.exists())
        self.assertTrue(
            tiles.exclude(resourceinstance_id=self.resource.resourceinstanceid).exists()
        )

        filtered = self.framework.filter_resource_queryset(
            self.user, tiles, resourceinstance_field="resourceinstance_id"
        )

        self.assertEqual(set(filtered), set(granted_tiles))

    def test_filter_resource_queryset_only_counts_the_requested_permission(self):
        self.framework.assign_perm("change_resourceinstance", self.group, self.resource)
        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)

        viewable = self.framework.filter_resource_queryset(self.user, queryset)
        changeable = self.framework.filter_resource_queryset(
            self.user, queryset, permission="models.change_resourceinstance"
        )

        self.assertFalse(viewable.exists())
        self.assertEqual(
            list(changeable.values_list("resourceinstanceid", flat=True)),
            [self.resource.resourceinstanceid],
        )

    def test_filter_resource_queryset_invalid_permission_raises(self):
        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)

        with self.assertRaises(ValueError):
            self.framework.filter_resource_queryset(
                self.user, queryset, permission="models.view_resourceinstances"
            )

    def test_filter_resource_queryset_anonymous_user_sees_nothing(self):
        self.framework.assign_perm("view_resourceinstance", self.group, self.resource)
        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)

        filtered = self.framework.filter_resource_queryset(AnonymousUser(), queryset)

        self.assertFalse(filtered.exists())

    def test_filter_resource_queryset_superuser_bypass(self):
        """
        Superusers are not filtered at all.
        """
        superuser = Mock()
        superuser.is_superuser = True

        queryset = ResourceInstance.objects.filter(graph_id=self.data_type_graphid)
        filtered = self.framework.filter_resource_queryset(superuser, queryset)

        self.assertEqual(
            set(queryset.values_list("resourceinstanceid", flat=True)),
            set(filtered.values_list("resourceinstanceid", flat=True)),
        )
