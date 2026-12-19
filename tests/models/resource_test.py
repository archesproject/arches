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

import json
import time
import uuid
from unittest.mock import patch

from django.contrib.auth.models import User, Group, Permission
from django.db import connection
from django.http import HttpRequest
from django.urls import reverse
from django.test.client import Client
from django.test.utils import CaptureQueriesContext
from guardian.shortcuts import assign_perm, get_perms
from arches.app.models import models
from arches.app.models.graph import Graph
from arches.app.models.resource import Resource
from arches.app.models.tile import Tile
from arches.app.utils.betterJSONSerializer import JSONSerializer
from arches.app.utils.exceptions import (
    InvalidNodeNameException,
    MultipleNodesFoundException,
)
from arches.app.utils.index_database import (
    index_resources_by_type,
    index_resources_using_singleprocessing,
)
from arches.app.utils.permission_backend import (
    user_can_edit_resource,
    user_can_delete_resource,
    check_resource_instance_permissions,
)
from arches.test.utils import sync_overridden_test_settings_to_arches
from tests.base_test import ArchesTestCase
from tests.constants import AllDatatypesTestGraph

from django.test import override_settings

# these tests can be run from the command line via
# python manage.py test tests.models.resource_test --settings="tests.test_settings"


class ResourceTests(ArchesTestCase):
    graph_fixtures = ["Resource Test Model", "All_Datatypes"]

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        cls.client = Client()
        cls.client.login(username="admin", password="admin")

        cls.search_model_graphid = uuid.UUID("c9b37a14-17b3-11eb-a708-acde48001122")
        cls.search_model_cultural_period_nodeid = "c9b3882e-17b3-11eb-a708-acde48001122"
        cls.search_model_creation_date_nodeid = "c9b38568-17b3-11eb-a708-acde48001122"
        cls.search_model_destruction_date_nodeid = (
            "c9b3828e-17b3-11eb-a708-acde48001122"
        )
        cls.search_model_name_nodeid = "c9b37b7c-17b3-11eb-a708-acde48001122"
        cls.search_model_sensitive_info_nodeid = "c9b38aea-17b3-11eb-a708-acde48001122"
        cls.search_model_geom_nodeid = "c9b37f96-17b3-11eb-a708-acde48001122"

        cls.user = User.objects.create_user(
            "test", "test@archesproject.org", "password"
        )
        cls.user.groups.add(Group.objects.get(name="Guest"))

        cls.permissioned_user = User.objects.create_user(
            "permissioned_test_user",
            "permissioned_test_user@archesproject.org",
            "password",
        )
        cls.permissioned_user.groups.add(Group.objects.get(name="Resource Reviewer"))
        cls.permissioned_user.user_permissions.add(
            Permission.objects.get(
                codename="can_edit_all_resource_instance_lifecycle_states"
            )
        )
        cls.permissioned_user.user_permissions.add(
            Permission.objects.get(
                codename="can_delete_all_resource_instance_lifecycle_states"
            )
        )

        graph = Graph.objects.get(pk=cls.search_model_graphid)
        lifecycle_function = models.Function.objects.create(
            functionid=uuid.uuid4(),
            functiontype="lifecyclehandler",
            modulename="base.py",
            classname="BaseFunction",
        )
        models.FunctionXGraph.objects.create(
            graph=graph, function=lifecycle_function, config={}
        )
        graph.publish(user=cls.user)

        nodegroup = models.NodeGroup.objects.get(
            pk=cls.search_model_destruction_date_nodeid
        )
        assign_perm("no_access_to_nodegroup", cls.user, nodegroup)

        # Add a concept that defines a min and max date
        concept = {
            "id": "00000000-0000-0000-0000-000000000001",
            "legacyoid": "ARCHES",
            "nodetype": "ConceptScheme",
            "values": [],
            "subconcepts": [
                {
                    "values": [
                        {
                            "value": "Mock concept",
                            "language": "en",
                            "category": "label",
                            "type": "prefLabel",
                            "id": "",
                            "conceptid": "",
                        },
                        {
                            "value": "1950",
                            "language": "en",
                            "category": "note",
                            "type": "min_year",
                            "id": "",
                            "conceptid": "",
                        },
                        {
                            "value": "1980",
                            "language": "en",
                            "category": "note",
                            "type": "max_year",
                            "id": "",
                            "conceptid": "",
                        },
                    ],
                    "relationshiptype": "hasTopConcept",
                    "nodetype": "Concept",
                    "id": "",
                    "legacyoid": "",
                    "subconcepts": [],
                    "parentconcepts": [],
                    "relatedconcepts": [],
                }
            ],
        }

        post_data = JSONSerializer().serialize(concept)
        content_type = "application/x-www-form-urlencoded"
        response = cls.client.post(
            reverse(
                "concept", kwargs={"conceptid": "00000000-0000-0000-0000-000000000001"}
            ),
            post_data,
            content_type,
        )
        response_json = json.loads(response.content)
        valueid = response_json["subconcepts"][0]["values"][0]["id"]
        cls.conceptid = response_json["subconcepts"][0]["id"]

        # Add resource with Name, Cultural Period, Creation Date and Geometry
        cls.test_resource = Resource(graph_id=cls.search_model_graphid)

        # Add Name
        tile = Tile(
            data={
                cls.search_model_name_nodeid: {
                    "en": {"value": "Test Name 1"},
                    "es": {"value": "Prueba Nombre 1"},
                }
            },
            nodegroup_id=cls.search_model_name_nodeid,
        )
        cls.test_resource.tiles.append(tile)

        # Add Cultural Period
        tile = Tile(
            data={cls.search_model_cultural_period_nodeid: [valueid]},
            nodegroup_id=cls.search_model_cultural_period_nodeid,
        )
        cls.test_resource.tiles.append(tile)

        # Add Creation Date
        tile = Tile(
            data={cls.search_model_creation_date_nodeid: "1941-01-01"},
            nodegroup_id=cls.search_model_creation_date_nodeid,
        )
        cls.test_resource.tiles.append(tile)

        # Add Geometry
        cls.geom = {
            "type": "FeatureCollection",
            "features": [
                {
                    "geometry": {"type": "Point", "coordinates": [0, 0]},
                    "type": "Feature",
                    "properties": {},
                }
            ],
        }
        tile = Tile(
            data={cls.search_model_geom_nodeid: cls.geom},
            nodegroup_id=cls.search_model_geom_nodeid,
        )
        cls.test_resource.tiles.append(tile)

        cls.lifecycle = models.ResourceInstanceLifecycle.objects.create(
            id=uuid.uuid4(), name="Test Lifecycle"
        )
        cls.state1 = models.ResourceInstanceLifecycleState.objects.create(
            id=uuid.uuid4(), name="State 1", resource_instance_lifecycle=cls.lifecycle
        )
        cls.state2 = models.ResourceInstanceLifecycleState.objects.create(
            id=uuid.uuid4(), name="State 2", resource_instance_lifecycle=cls.lifecycle
        )
        cls.state2.can_edit_resource_instances = True
        cls.state2.can_delete_resource_instances = True
        cls.state2.save()

        cls.test_resource.resource_instance_lifecycle_state = cls.state1

        cls.test_resource.save()
        # add delay to allow for indexes to be updated
        time.sleep(1)

    def _create_tile_node_value_for_all_datatypes_resource(
        self,
        datatype_name,
        node,
        related_resource_id,
    ):
        if datatype_name == "number":
            return 3.14
        if datatype_name == "boolean":
            return True
        if datatype_name in ["domain-value", "domain-value-list"]:
            node_options = node.config.get("options", []) if node.config else []
            first_option_id = str(node_options[0]["id"]) if node_options else None
            if datatype_name == "domain-value":
                return first_option_id
            else:
                return [first_option_id]

        if datatype_name in ["concept", "concept-list"]:
            concept_value = str(models.Value.objects.order_by("pk").first().valueid)
            if datatype_name == "concept":
                return concept_value
            else:
                return [concept_value]

        if datatype_name == "file-list":
            return []
        if datatype_name == "annotation":
            return {
                "type": "FeatureCollection",
                "features": [],
            }
        if datatype_name == "resource-instance":
            return [
                {
                    "resourceId": str(related_resource_id),
                    "relationship": "",
                    "inverseRelationship": "",
                }
            ]

        if datatype_name == "resource-instance-list":
            return [
                {
                    "resourceId": str(related_resource_id),
                    "relationship": "",
                    "inverseRelationship": "",
                }
            ]

        if datatype_name == "date":
            return "2020-01-01"
        if datatype_name == "edtf":
            return "2020"
        if datatype_name == "geojson-feature-collection":
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "geometry": {"type": "Point", "coordinates": [0, 0]},
                        "type": "Feature",
                        "properties": {},
                    }
                ],
            }
        if datatype_name == "string":
            return {"en": {"value": "copy string", "direction": "ltr"}}
        if datatype_name == "non-localized-string":
            return "copy non localized"
        if datatype_name == "node-value":
            return None

        return None

    def _create_all_datatypes_resource(self):
        all_datatypes_graph = Graph.objects.get(pk=AllDatatypesTestGraph.GRAPH_ID.value)
        all_datatypes_resource = Resource(graph=all_datatypes_graph)
        related_resource = Resource(graph=all_datatypes_graph)
        related_resource.save(index=False)

        nodes = (
            models.Node.objects.filter(graph_id=all_datatypes_graph.pk, istopnode=False)
            .exclude(datatype="semantic")
            .order_by("nodegroup_id", "name")
        )

        nodes_by_nodegroup = {}
        for node in nodes:
            nodes_by_nodegroup.setdefault(node.nodegroup_id, []).append(node)

        for sortorder, nodegroup_id in enumerate(nodes_by_nodegroup):
            tile_data = {}
            for node in nodes_by_nodegroup[nodegroup_id]:
                node_value = self._create_tile_node_value_for_all_datatypes_resource(
                    datatype_name=node.datatype,
                    node=node,
                    related_resource_id=related_resource.pk,
                )
                tile_data[str(node.pk)] = node_value

            tile_for_nodegroup = Tile(
                data=tile_data,
                nodegroup_id=nodegroup_id,
                sortorder=sortorder,
            )
            all_datatypes_resource.tiles.append(tile_for_nodegroup)
        all_datatypes_resource.save(index=False)
        return all_datatypes_resource

    def test_bulk_save_stamps_publication_and_lifecycle_state(self):
        resource = Resource(graph_id=self.search_model_graphid)
        resource.tiles.append(
            Tile(
                data={self.search_model_name_nodeid: {"en": {"value": "Bulk Name"}}},
                nodegroup_id=self.search_model_name_nodeid,
                resourceinstance=resource,
            )
        )

        Resource.bulk_save([resource])

        saved_resource = models.ResourceInstance.objects.get(pk=resource.pk)
        self.assertEqual(
            saved_resource.graph_publication_id,
            Graph.objects.get(pk=self.search_model_graphid).publication_id,
        )
        self.assertIsNotNone(saved_resource.resource_instance_lifecycle_state_id)

    def test_update_resource_instance_lifecycle_state_success(self):
        self.test_resource.graph.resource_instance_lifecycle = self.lifecycle
        self.test_resource.graph.save()

        updated_state = self.test_resource.update_resource_instance_lifecycle_state(
            self.permissioned_user, self.state2
        )

        self.assertEqual(updated_state.pk, self.state2.pk)
        self.assertEqual(
            self.test_resource.resource_instance_lifecycle_state.pk, self.state2.pk
        )

    def test_update_resource_instance_lifecycle_state_invalid_lifecycle(self):
        different_lifecycle = models.ResourceInstanceLifecycle.objects.create(
            id=uuid.uuid4(), name="Different Lifecycle"
        )
        different_state = models.ResourceInstanceLifecycleState.objects.create(
            id=uuid.uuid4(),
            name="Different State",
            resource_instance_lifecycle=different_lifecycle,
        )

        with self.assertRaisesMessage(
            ValueError,
            "The given ResourceInstanceLifecycleState is not part of the model's ResourceInstanceLifecycle.",
        ):
            self.test_resource.update_resource_instance_lifecycle_state(
                self.permissioned_user, different_state
            )

    def test_failing_lifecycle_handler_rolls_back_the_state_change(self):
        self.test_resource.graph.resource_instance_lifecycle = self.lifecycle
        self.test_resource.graph.save()

        with (
            patch(
                "arches.app.models.models.ResourceInstance.run_lifecycle_handlers",
                side_effect=ValueError("Handler failed"),
            ),
            self.assertRaisesMessage(ValueError, "Handler failed"),
        ):
            self.test_resource.update_resource_instance_lifecycle_state(
                self.permissioned_user, self.state2
            )

        self.assertEqual(
            models.ResourceInstance.objects.get(
                pk=self.test_resource.pk
            ).resource_instance_lifecycle_state_id,
            self.state1.pk,
        )
        self.assertFalse(
            models.EditLog.objects.filter(
                resourceinstanceid=str(self.test_resource.pk),
                edittype="update_resource_instance_lifecycle_state",
            ).exists()
        )

    def test_lifecycle_handlers_receive_the_request(self):
        self.test_resource.graph.resource_instance_lifecycle = self.lifecycle
        self.test_resource.graph.save()
        request = HttpRequest()
        request.user = self.permissioned_user

        with patch(
            "arches.app.models.models.ResourceInstance.run_lifecycle_handlers"
        ) as run_lifecycle_handlers:
            self.test_resource.update_resource_instance_lifecycle_state(
                self.permissioned_user, self.state2, request=request
            )

        self.assertIs(run_lifecycle_handlers.call_args.kwargs["request"], request)

    def test_update_resource_instance_lifecycle_state_no_change(self):
        self.test_resource.graph.resource_instance_lifecycle = self.lifecycle
        self.test_resource.graph.save()

        same_state = self.test_resource.update_resource_instance_lifecycle_state(
            self.permissioned_user, self.state1
        )

        self.assertEqual(same_state.pk, self.state1.pk)
        self.assertEqual(
            self.test_resource.resource_instance_lifecycle_state.pk, self.state1.pk
        )

    def test_lifecycle_permissions(self):
        self.test_resource.graph.resource_instance_lifecycle = self.lifecycle
        self.test_resource.graph.save()
        self.user.groups.add(Group.objects.get(name="Resource Editor"))

        self.test_resource.update_resource_instance_lifecycle_state(
            self.permissioned_user, self.state1
        )
        self.assertEqual(
            user_can_edit_resource(
                self.user, resourceid=None, resource=self.test_resource
            ),
            False,
        )

        self.assertEqual(
            user_can_edit_resource(
                self.permissioned_user, resourceid=None, resource=self.test_resource
            ),
            True,
        )

        self.assertEqual(
            user_can_delete_resource(
                self.user, resourceid=None, resource=self.test_resource
            ),
            False,
        )

        self.assertEqual(
            user_can_delete_resource(
                self.permissioned_user, resourceid=None, resource=self.test_resource
            ),
            True,
        )
        self.test_resource.update_resource_instance_lifecycle_state(
            self.permissioned_user, self.state2
        )
        self.assertEqual(
            user_can_edit_resource(
                self.user, resourceid=None, resource=self.test_resource
            ),
            True,
        )

        self.assertEqual(
            user_can_edit_resource(
                self.permissioned_user, resourceid=None, resource=self.test_resource
            ),
            True,
        )

        self.assertEqual(
            user_can_delete_resource(
                self.user, resourceid=None, resource=self.test_resource
            ),
            True,
        )

        self.assertEqual(
            user_can_delete_resource(
                self.permissioned_user, resourceid=None, resource=self.test_resource
            ),
            True,
        )

    def test_reviewer_cannot_delete_when_lifecycle_state_forbids_deletion(self):
        """A Resource Reviewer is refused deletion of a resource whose
        lifecycle state has can_delete_resource_instances set to False,
        unless the reviewer also holds
        can_delete_all_resource_instance_lifecycle_states.

        Arches ships Active and Retired as non-deletable in the default
        lifecycle. The Bulk Data Deletion module has no permission check of
        its own, so Resource.delete() is its only gate.

        The test checks that the row still exists, not only the return
        value. Bulk Data Deletion ignores the return value, so only the
        surviving row proves the refusal.
        """
        self.state1.can_delete_resource_instances = False
        self.state1.save()
        self.test_resource.resource_instance_lifecycle_state = self.state1
        self.test_resource.save()

        reviewer = User.objects.create_user(
            "reviewer_without_lifecycle_override",
            "reviewer_without_lifecycle_override@archesproject.org",
            "password",
        )
        reviewer.groups.add(Group.objects.get(name="Resource Reviewer"))
        self.assertFalse(
            reviewer.has_perm(
                "models.can_delete_all_resource_instance_lifecycle_states"
            )
        )

        resourceid = self.test_resource.pk
        permitted = self.test_resource.delete(user=reviewer)

        self.assertTrue(
            models.ResourceInstance.objects.filter(pk=resourceid).exists(),
            "the resource row was deleted even though deletion should be refused",
        )
        self.assertFalse(permitted)

    def test_reviewer_can_still_delete_when_lifecycle_state_allows_deletion(self):
        """A Resource Reviewer still deletes a resource whose lifecycle
        state permits deletion.

        This test pairs with
        test_reviewer_cannot_delete_when_lifecycle_state_forbids_deletion,
        which alone also passes if every reviewer is refused. Together they
        show that the refusal depends on the lifecycle state.
        """
        self.assertTrue(self.state2.can_delete_resource_instances)
        self.test_resource.resource_instance_lifecycle_state = self.state2
        self.test_resource.save()

        reviewer = User.objects.create_user(
            "reviewer_without_lifecycle_override",
            "reviewer_without_lifecycle_override@archesproject.org",
            "password",
        )
        reviewer.groups.add(Group.objects.get(name="Resource Reviewer"))

        resourceid = self.test_resource.pk
        permitted = self.test_resource.delete(user=reviewer)

        self.assertTrue(permitted)
        self.assertFalse(
            models.ResourceInstance.objects.filter(pk=resourceid).exists(),
            "the resource row survived a permitted deletion",
        )

    @patch("arches.app.functions.base.BaseFunction.on_update_lifecycle_state")
    def test_run_lifecycle_functions(self, mock_on_update_lifecycle_state):
        self.test_resource.run_lifecycle_handlers(self.state2)
        mock_on_update_lifecycle_state.assert_called_once()

    def test_get_node_value_string(self):
        """
        Query a string value
        """
        node_name = "Name"
        result = self.test_resource.get_node_values(node_name)
        self.assertEqual("Test Name 1", result[0]["en"]["value"])
        self.assertEqual("Prueba Nombre 1", result[0]["es"]["value"])

    def test_get_node_value_date(self):
        """
        Query a date value
        """
        node_name = "Creation Date"
        result = self.test_resource.get_node_values(node_name)
        self.assertEqual("1941-01-01", result[0])

    def test_get_node_value_concept(self):
        """
        Query a concept value
        """
        node_name = "Cultural Period Concept"
        result = self.test_resource.get_node_values(node_name)
        self.assertEqual("Mock concept", result[0])

    def test_get_not_existing_value_from_concept(self):
        """
        Query a concept node without a value
        """

        test_resource_no_value = Resource(graph_id=self.search_model_graphid)
        tile = Tile(
            data={self.search_model_cultural_period_nodeid: ""},
            nodegroup_id=self.search_model_cultural_period_nodeid,
        )
        test_resource_no_value.tiles.append(tile)
        test_resource_no_value.save()

        node_name = "Cultural Period Concept"
        result = test_resource_no_value.get_node_values(node_name)
        self.assertEqual(None, result[0])
        test_resource_no_value.delete()

    def test_get_value_from_not_existing_concept(self):
        """
        Query a concept value that does not exist
        """
        node_name = "Not Existing Concept"
        with self.assertRaises(InvalidNodeNameException):
            self.test_resource.get_node_values(node_name)

    def test_get_duplicate_node_value_concept(self):
        """
        Query a concept value on a node that exists twice
        """
        node_name = "Duplicate Node Concept"
        with self.assertRaises(MultipleNodesFoundException):
            self.test_resource.get_node_values(node_name)

    def test_get_node_value_geometry(self):
        """
        Query a geometry value
        """
        node_name = "Geometry"
        result = self.test_resource.get_node_values(node_name)
        self.assertEqual(self.geom, result[0])

    def test_reindex_by_resource_type(self):
        """
        Test re-index a resource by type
        """

        time.sleep(1)
        result = index_resources_by_type(
            [self.search_model_graphid], clear_index=True, batch_size=4000
        )

        self.assertEqual(result, "Passed")

    @override_settings(
        ELASTICSEARCH_CUSTOM_INDEXES=[
            {
                "module": "arches.app.search.base_index.BaseIndex",
                "name": "mock",
                "should_update_asynchronously": True,
            }
        ]
    )
    @patch("arches.app.search.base_index.BaseIndex.delete_resources")
    def test_delete_acts_on_custom_indices(self, mock):
        other_resource = Resource(pk=uuid.uuid4())
        with sync_overridden_test_settings_to_arches():
            self.test_resource.delete_index(other_resource.pk)
        # delete_resources() was called with the correct resource id.
        self.assertEqual(other_resource.pk, mock._mock_call_args[1]["resources"].pk)

    def test_publication_restored_on_save(self):
        """
        If a resource lacks a graph publication, it is restored by a call to save().
        """
        # Hack out the graph publication (bypass the guard in save())
        models.ResourceInstance.objects.filter(pk=self.test_resource.pk).update(
            graph_publication=None
        )
        self.test_resource.refresh_from_db()
        # Ensure test setup is good
        self.assertIsNone(self.test_resource.graph_publication)

        # update_or_create() delegates to save()
        obj, created = models.ResourceInstance.objects.filter(
            pk=self.test_resource.pk
        ).update_or_create(
            pk=self.test_resource.pk,
            graph=self.test_resource.graph,
        )
        obj.refresh_from_db()  # give test opportunity to fail on Django 4.2+

        self.assertIsNotNone(obj.graph_publication)

    def test_creator_has_permissions(self):
        """
        Test user that created instance has full permissions
        """

        user = User.objects.create_user(
            username="sam", email="sam@samsclub.com", password="Test12345!"
        )
        user.save()
        group = Group.objects.get(name="Resource Editor")
        group.user_set.add(user)
        test_resource = Resource(graph_id=self.search_model_graphid)
        test_resource.save(user=user)
        perms = set(get_perms(user, test_resource))
        self.assertNotEqual(
            perms,
            {
                "view_resourceinstance",
                "change_resourceinstance",
                "delete_resourceinstance",
            },
        )
        self.assertEqual(test_resource.principaluser, user)

    def test_provisional_user_can_delete_own_resource(self):
        """
        Test provisional user can delete resource instance they created
        """

        user = User.objects.create_user(
            username="sam", email="sam@samsclub.com", password="Test12345!"
        )
        user.save()
        group = Group.objects.get(name="Resource Editor")
        group.user_set.add(user)
        test_resource = Resource(graph_id=self.search_model_graphid)
        test_resource.save(user=user)

        other_user = User.objects.create_user(
            username="fred", email="fred@samsclub.com", password="Test12345!"
        )
        other_user.save()
        group = Group.objects.get(name="Resource Editor")
        group.user_set.add(other_user)

        with self.subTest(user="can't delete"):
            result = test_resource.delete(user=other_user)
            self.assertFalse(result)

        with self.subTest(user="can delete"):
            result = test_resource.delete(user=user)
            self.assertTrue(result)

        with self.subTest(user="can't delete"):
            test_resource = Resource(graph_id=self.search_model_graphid)
            test_resource.save(user=user)
            edit_log_entry = models.EditLog.objects.get(
                resourceinstanceid=test_resource.pk, edittype="create"
            )
            edit_log_entry.userid = ""
            edit_log_entry.save()
            result = test_resource.delete(user=user)
            self.assertFalse(result)

    def test_calculate_descriptors(self):
        """
        this is a test for the ticket #12272
        Test that descriptors are calculated correctly when
        saving a resource instance with tiles appended directly
        """

        graph = Graph.objects.create_graph(
            name="Descriptor Test Graph", is_resource=True
        )
        node_group = models.NodeGroup.objects.create()
        string_node = models.Node.objects.create(
            graph=graph,
            nodegroup=node_group,
            name="String Node",
            datatype="string",
            istopnode=False,
        )
        graph.add_node(string_node)

        edge = models.Edge.objects.create(
            graph=graph, domainnode=graph.root, rangenode=string_node
        )
        graph.add_edge(edge)
        graph.add_card(
            models.CardModel(
                graph=graph,
                nodegroup=node_group,
                description="Test Card",
            )
        )

        # Configure the primary descriptor to use the string node
        models.FunctionXGraph.objects.create(
            graph=graph,
            function_id="60000000-0000-0000-0000-000000000001",
            config={
                "descriptor_types": {
                    "name": {
                        "nodegroup_id": str(node_group.nodegroupid),
                        "string_template": "<String Node>",
                    },
                    "map_popup": {
                        "nodegroup_id": str(node_group.nodegroupid),
                        "string_template": "<String Node>",
                    },
                    "description": {
                        "nodegroup_id": str(node_group.nodegroupid),
                        "string_template": "<String Node>",
                    },
                },
            },
        )
        user = self.test_users["admin"]
        graph.save(validate=False)
        # Publish the graph to make it available for resources
        graph.publish(user=user)

        resource = Resource(graph=graph)
        tile = Tile(
            nodegroup=node_group,
            resourceinstance=resource,
            data={
                str(string_node.pk): {
                    "en": {"value": "test value", "direction": "ltr"},
                }
            },
            sortorder=0,
        )
        resource.tiles.append(tile)
        resource.save()

        for display_type in (
            resource.displayname,
            resource.displaydescription,
            resource.map_popup,
        ):
            with self.subTest(display_type=display_type):
                self.assertEqual(display_type(), "test value")

    def test_recalculate_descriptors_prefetch_related_objects(self):
        other_graph = Graph.objects.create_graph(name="Other graph", is_resource=True)
        r1 = Resource(graph_id=self.search_model_graphid)
        r2 = Resource(graph_id=other_graph.pk)
        r1_tile = Tile(
            data={self.search_model_creation_date_nodeid: "1941-01-01"},
            nodegroup_id=self.search_model_creation_date_nodeid,
        )
        r1.tiles.append(r1_tile)
        r1.save(index=False)
        r2.save(index=False)

        # Ensure we start from scratch
        r1.descriptor_function = None
        r2.descriptor_function = None

        serialized_graph = None  # stored off during test
        for test_name, resources in (
            ("array", [r1, r2]),
            ("queryset", Resource.objects.filter(pk__in=[r1.pk, r2.pk])),
        ):
            with (
                self.subTest(iterable=test_name),
                CaptureQueriesContext(connection) as queries,
            ):
                index_resources_using_singleprocessing(
                    resources, recalculate_descriptors=True, quiet=True
                )

                function_x_graph_selects = [
                    q
                    for q in queries
                    if q["sql"].startswith('SELECT "functions_x_graphs"."id"')
                ]
                self.assertEqual(len(function_x_graph_selects), 1)

                tile_selects = [
                    q for q in queries if q["sql"].startswith('SELECT "tiles"."tileid"')
                ]
                self.assertEqual(len(tile_selects), 1)

                non_guardian_user_selects = [
                    q
                    for q in queries
                    if q["sql"].endswith('FROM "auth_user"') and "guardian" not in q
                ]
                self.assertEqual(len(non_guardian_user_selects), 1)

            # Try again with providing the serialized graph up front.
            for resource in resources:
                if resource.serialized_graph:
                    serialized_graph = resource.serialized_graph
                resource.serialized_graph = None

            with (
                self.subTest(iterable=test_name),
                CaptureQueriesContext(connection) as queries,
            ):
                index_resources_using_singleprocessing(
                    resources,
                    recalculate_descriptors=True,
                    quiet=True,
                    serialized_graph=serialized_graph,
                )
                published_graph_selects = [
                    q
                    for q in queries
                    if q["sql"].startswith('SELECT "published_graphs"."id"')
                ]
                self.assertEqual(len(published_graph_selects), 0)

    def test_self_referring_resource_instance_descriptor(self):
        # Create a nodegroup with a string node and a resource-instance node.
        graph = Graph.objects.create_graph(
            name="Self-referring descriptor test", is_resource=True
        )
        nodegroup = models.NodeGroup.objects.create()
        string_node = models.Node.objects.create(
            pk=nodegroup.pk,
            graph=graph,
            nodegroup=nodegroup,
            name="String Node",
            datatype="string",
            istopnode=False,
        )
        resource_instance_node = models.Node.objects.create(
            graph=graph,
            nodegroup=nodegroup,
            name="Resource Node",
            datatype="resource-instance",
            istopnode=False,
        )
        nodegroup.grouping_node = string_node
        nodegroup.save()

        # Configure the primary descriptor to use the string node
        models.FunctionXGraph.objects.create(
            graph=graph,
            function_id="60000000-0000-0000-0000-000000000001",
            config={
                "descriptor_types": {
                    "name": {
                        "nodegroup_id": str(nodegroup.nodegroupid),
                        # The bug report did not have <Resource Node> in the descriptor
                        # template, but including it here to allow the assertion to fail
                        "string_template": "<String Node> <Resource Node>",
                    },
                    "map_popup": {
                        "nodegroup_id": None,
                        "string_template": "",
                    },
                    "description": {
                        "nodegroup_id": None,
                        "string_template": "",
                    },
                },
            },
        )

        # Create a tile that references itself
        resource = models.ResourceInstance.objects.create(graph=graph)
        tile = models.TileModel.objects.create(
            nodegroup_id=nodegroup.pk,
            resourceinstance=resource,
            data={
                str(string_node.pk): {
                    "en": {"value": "test value", "direction": "ltr"},
                },
                str(resource_instance_node.pk): [
                    {
                        "resourceId": str(resource.pk),
                        "relationship": "",
                        "inverseRelationship": "",
                    }
                ],
            },
            sortorder=0,
        )
        models.ResourceXResource.objects.create(
            node=resource_instance_node,
            from_resource=resource,
            to_resource=resource,
            tile=tile,
        )
        r = Resource.objects.get(pk=resource.pk)
        r.save_descriptors()

        # Until 7.4, a RecursionError was caught after this value was repeated many times.
        self.assertEqual(r.displayname(), "test value ")

    @patch("django.contrib.auth.models.User.has_perm")
    def test_user_can_see_edit_history_if_resource_editor(self, mock_has_perm):
        user = User.objects.create_user(
            username="john", email="john@archesproject.org", password="Test12345!"
        )
        user.save()
        group = Group.objects.get(name="Resource Editor")
        group.user_set.add(user)

        self.client.login(username="john", password="Test12345!")
        self.client.get(reverse("resource_edit_log", args=[self.test_resource.pk]))
        mock_has_perm.assert_any_call(
            "read_nodegroup", self.test_resource.tiles[0].nodegroup
        )

    def test_nested_tile_copy(self):
        """Verify parent-child tile relationships are preserved during Resource.copy()."""
        parent_nodegroup = models.NodeGroup.objects.get(
            pk="c9b38db0-17b3-11eb-a708-acde48001122"
        )
        child_nodegroup = models.NodeGroup.objects.get(
            parentnodegroup=parent_nodegroup,
            pk="c9b3906c-17b3-11eb-a708-acde48001122",
        )

        resource = Resource(graph_id=self.search_model_graphid)
        parent_tile = Tile(
            data={str(parent_nodegroup.pk): None},
            nodegroup=parent_nodegroup,
            sortorder=0,
        )
        child_tile = Tile(
            data={str(child_nodegroup.pk): None},
            nodegroup=child_nodegroup,
            parenttile=parent_tile,
            sortorder=0,
        )
        parent_tile.tiles.append(child_tile)
        resource.tiles.append(parent_tile)
        resource.save(index=False)

        copied_resource = resource.copy()
        copied_resource.save()

        self.assertEqual(len(copied_resource.tiles), 1)
        copied_parent = copied_resource.tiles[0]
        self.assertEqual(len(copied_parent.tiles), 1)
        copied_child = copied_parent.tiles[0]

        self.assertNotEqual(parent_tile.tileid, copied_parent.tileid)
        self.assertNotEqual(child_tile.tileid, copied_child.tileid)
        self.assertEqual(str(copied_child.parenttile_id), str(copied_parent.tileid))
        self.assertEqual(copied_child.data, child_tile.data)

    def test_resource_copy(self):
        """
        Test copy method of proxy model, expects side effects to be run
        """
        self.maxDiff = None
        all_datatypes_resource = self._create_all_datatypes_resource()
        copied_resource = all_datatypes_resource.copy()
        copied_resource.save()

        self.assertNotEqual(all_datatypes_resource.pk, copied_resource.pk)
        self.assertEqual(all_datatypes_resource.graph_id, copied_resource.graph_id)
        self.assertEqual(len(all_datatypes_resource.tiles), len(copied_resource.tiles))

        # copy() reads the original's tiles straight off an unordered queryset,
        # so pair the two lists up by sortorder rather than by position.
        original_tiles = sorted(
            all_datatypes_resource.tiles, key=lambda tile: tile.sortorder
        )
        copied_tiles = sorted(copied_resource.tiles, key=lambda tile: tile.sortorder)

        for original_tile, copied_tile in zip(
            original_tiles,
            copied_tiles,
        ):
            self.assertEqual(
                str(original_tile.nodegroup_id), str(copied_tile.nodegroup_id)
            )
            self.assertEqual(original_tile.sortorder, copied_tile.sortorder)
            if original_tile.find_nodegroup_alias() == "resource_instance":
                nodeids = list(original_tile.data.keys())
                for nodeid in nodeids:
                    original_value = original_tile.data[nodeid][0]
                    copied_value = copied_tile.data[nodeid][0]
                    self.assertEqual(
                        original_value["resourceId"],
                        copied_value["resourceId"],
                    )
                    self.assertEqual(
                        original_value["relationship"],
                        copied_value["relationship"],
                    )
                    self.assertEqual(
                        original_value["inverseRelationship"],
                        copied_value["inverseRelationship"],
                    )
                    copied_cross_record = copied_value["resourceXresourceId"]
                    self.assertNotEqual(
                        original_value["resourceXresourceId"],
                        copied_cross_record,
                    )
                    self.assertTrue(
                        models.ResourceXResource.objects.filter(
                            tile_id=copied_tile.tileid,
                            resourcexid=copied_cross_record,
                        ).exists()
                    )

            else:
                self.assertEqual(original_tile.data, copied_tile.data)

    def test_resource_instance_copy(self):
        """
        Test copy method of base model, no side effects are expected
        """
        self.maxDiff = None
        all_datatypes_resource = self._create_all_datatypes_resource()
        original_pk = all_datatypes_resource.pk
        resource_instance = models.ResourceInstance.objects.get(pk=original_pk)

        with CaptureQueriesContext(connection) as ctx:
            copied_instance, copied_tiles = resource_instance._copy()
        # 1: tile queryset, 2: prefetch nodegroup, 3: prefetch node_set
        self.assertLessEqual(len(ctx), 3)

        models.ResourceInstance.save(copied_instance)
        models.TileModel.objects.bulk_create(copied_tiles)

        self.assertEqual(all_datatypes_resource.pk, original_pk)
        self.assertNotEqual(original_pk, copied_instance.pk)
        self.assertEqual(all_datatypes_resource.graph_id, copied_instance.graph_id)

        original_tiles = models.TileModel.objects.filter(
            resourceinstance=original_pk
        ).order_by("sortorder")
        copied_tiles = models.TileModel.objects.filter(
            resourceinstance=copied_instance.pk
        ).order_by("sortorder")

        self.assertEqual(original_tiles.count(), copied_tiles.count())

        for original_tile, copied_tile in zip(original_tiles, copied_tiles):
            self.assertNotEqual(original_tile.tileid, copied_tile.tileid)
            self.assertEqual(
                str(original_tile.nodegroup_id), str(copied_tile.nodegroup_id)
            )
            self.assertEqual(original_tile.sortorder, copied_tile.sortorder)
            if original_tile.find_nodegroup_alias() == "resource_instance":
                nodeids = list(original_tile.data.keys())
                for nodeid in nodeids:
                    original_value = original_tile.data[nodeid][0]
                    copied_value = copied_tile.data[nodeid][0]
                    self.assertEqual(
                        original_value["resourceId"],
                        copied_value["resourceId"],
                    )
                    self.assertEqual(
                        original_value["relationship"],
                        copied_value["relationship"],
                    )
                    self.assertEqual(
                        original_value["inverseRelationship"],
                        copied_value["inverseRelationship"],
                    )
                    copied_cross_record = copied_value["resourceXresourceId"]
                    self.assertNotEqual(
                        original_value["resourceXresourceId"],
                        copied_cross_record,
                    )
                    # _copy() on the base model does not run side effects,
                    # a ResourceXResource record will not have been created for the copied tile
                    self.assertEqual(copied_cross_record, "")
            else:
                self.assertEqual(original_tile.data, copied_tile.data)
