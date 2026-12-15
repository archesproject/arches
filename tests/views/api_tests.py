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
import os
import uuid
from base64 import b64encode
from unittest.mock import patch

from tests.base_test import ArchesTestCase
from tests.utils.permission_test_utils import add_users
from django.urls import reverse
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core import management
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.client import RequestFactory
from django.test.utils import override_settings
from django.test.utils import captured_stdout
from guardian.shortcuts import assign_perm

from arches.app.views.api import APIBase
from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.models.graph import Graph
from arches.app.models.resource import Resource
from arches.app.utils.betterJSONSerializer import JSONSerializer, JSONDeserializer

# these tests can be run from the command line via
# python manage.py test tests.views.api_tests --settings="tests.test_settings"


class ResourceAPITests(ArchesTestCase):
    graph_fixtures = ["Data_Type_Model"]
    data_type_graphid = "330802c5-95bd-11e8-b7ac-acde48001122"
    non_legacy_resource_instanceid = "eb817333-2010-4cf5-a6e9-88003bfa8b64"

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        add_users()

        # add resource and tile not sourced from legacy_load_testing_package
        cls.non_legacy_resource = Resource.objects.create(
            pk=uuid.UUID(cls.non_legacy_resource_instanceid),
            graph_id=cls.data_type_graphid,
        )
        models.TileModel.objects.create(
            nodegroup_id=uuid.UUID("e7364d1e-95c4-11e8-9e7c-acde48001122"),
            data={
                "e7364d1e-95c4-11e8-9e7c-acde48001122": None,
                "f08a3057-95c4-11e8-9761-acde48001122": 55,
            },
            resourceinstance=cls.non_legacy_resource,
        )

        cls.legacy_load_testing_package()
        with open(
            os.path.join("tests/fixtures/resource_graphs/unique_graph_shape.json"), "r"
        ) as f:
            json = JSONDeserializer().deserialize(f)
            cls.unique_graph = Graph(json["graph"][0])
            cls.unique_graph.publish(user=None)
            cls.unique_graph.save()

        with open(
            os.path.join("tests/fixtures/resource_graphs/ambiguous_graph_shape.json"),
            "r",
        ) as f:
            json = JSONDeserializer().deserialize(f)
            cls.ambiguous_graph = Graph(json["graph"][0])
            cls.ambiguous_graph.publish(user=None)
            cls.ambiguous_graph.save()

        with open(
            os.path.join("tests/fixtures/resource_graphs/phase_type_assignment.json"),
            "r",
        ) as f:
            json = JSONDeserializer().deserialize(f)
            cls.phase_type_assignment_graph = Graph(json["graph"][0])
            cls.phase_type_assignment_graph.publish(user=None)
            cls.phase_type_assignment_graph.save()

        cls.data_type_graph = Graph.objects.get(pk=cls.data_type_graphid)
        cls.test_prj_user = models.ResourceInstance.objects.filter(
            graph=cls.data_type_graph
        ).first()
        cls.phase_type_graphid = "049fc0c8-fa36-11e6-9e3e-026d961c88e6"
        cls.phase_type_instance_resourceid = "603c707e-5558-43f5-a2aa-418988c16651"
        new_phase_type_instance = Resource(
            graph_id=cls.phase_type_graphid,
            resourceinstanceid=cls.phase_type_instance_resourceid,
        )
        new_phase_type_instance.save(index=False)
        new_phase_type_instance.index()

        relation = models.ResourceXResource(
            resourceinstancefrom_graphid_id=cls.data_type_graphid,
            resourceinstanceto_graphid_id=cls.phase_type_graphid,
            resourceinstanceidfrom_id=cls.test_prj_user.pk,
            resourceinstanceidto_id=cls.phase_type_instance_resourceid,
        )
        relation.save()

    def get_tile_by_id(self, tileid, tiles):
        for tile in tiles:
            if tile["tileid"] == tileid:
                return tile
        return None

    def test_api_base_view(self):
        """
        Test that our custom header parameters get pushed on to the GET QueryDict

        """
        factory = RequestFactory(HTTP_X_ARCHES_VER="2.1")
        view = APIBase.as_view()

        request = factory.get(reverse("api_node_value", kwargs={}), {"ver": "2.0"})
        request.user = None
        with self.assertLogs("django.request", level="WARNING"):
            response = view(request)
        self.assertEqual(request.GET.get("ver"), "2.0")

        request = factory.get(reverse("api_node_value"), kwargs={})
        request.user = None
        with self.assertLogs("django.request", level="WARNING"):
            response = view(request)
        self.assertEqual(request.GET.get("ver"), "2.1")

    def test_api_404(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(reverse("api_404"))
        self.assertEqual(
            set(json.loads(response.content)), {"message", "status", "success", "title"}
        )

    def test_api_resources_archesjson(self):
        """
        Test that resources POST and PUT accept arches-json format data.
        Uses GET and DELETE in testing.

        """
        # ==Arrange=========================================================================================

        test_resource_simple = {
            "displaydescription": " We're knights of the Round Table, we dance whene'er we're able.",
            "displayname": " Knights of Camelot",
            "graph_id": "330802c5-95bd-11e8-b7ac-acde48001122",
            "legacyid": "I have to push the pram a lot.",
            "map_popup": "We're knights of the Round Table, we dance whene'er we're able.",
            "resourceinstanceid": "075957c4-d97f-4986-8d27-c32b6dec8e62",
            "tiles": [
                {
                    "data": {
                        "46f4da0c-95bd-11e8-8f87-acde48001122": None,
                        "4f553551-95bd-11e8-8b48-acde48001122": {
                            "en": {"value": "Knights of Camelot", "direction": "ltr"}
                        },
                        "65f87f4c-95bd-11e8-b7a6-acde48001122": {
                            "en": {
                                "value": "We're knights of the Round Table, we dance whene'er we're able.",
                                "direction": "ltr",
                            }
                        },
                    },
                    "nodegroup_id": "46f4da0c-95bd-11e8-8f87-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "39cd6433-370c-471d-85a7-64de182fce6b",
                },
                {
                    "data": {
                        "be993840-95c3-11e8-b08a-acde48001122": None,
                        "dfb05368-95c3-11e8-809b-acde48001122": [
                            {
                                "file_id": "64d698ae-9c5f-433c-967a-f037261dc369",
                                "name": "ffffff",
                                "status": "",
                                "type": "",
                                "url": "/files/uploadedfiles/ffffff",
                            }
                        ],
                    },
                    "nodegroup_id": "be993840-95c3-11e8-b08a-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "a559fff5-2113-49c6-a34e-2e8b92a08a90",
                },
                {
                    "data": {
                        "e7364d1e-95c4-11e8-9e7c-acde48001122": None,
                        "f08a3057-95c4-11e8-9761-acde48001122": 63.0,
                    },
                    "nodegroup_id": "e7364d1e-95c4-11e8-9e7c-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "ecd96a8e-9f95-490a-8093-bbe157089656",
                },
                {
                    "data": {
                        "c0197fe6-95c5-11e8-8394-acde48001122": None,
                        "c7d493b3-95c5-11e8-b554-acde48001122": "true",
                        "df6311f3-95ed-11e8-a289-acde48001122": "true",
                    },
                    "nodegroup_id": "c0197fe6-95c5-11e8-8394-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "1c115557-8a9d-47a7-994f-11624e2efc88",
                },
                {
                    "data": {
                        "2e3b04c0-95ed-11e8-b68c-acde48001122": None,
                        "38870840-95ed-11e8-b2a9-acde48001122": {
                            "features": [
                                {
                                    "geometry": {
                                        "coordinates": [
                                            -122.3368509095547,
                                            37.10722439718975,
                                        ],
                                        "type": "Point",
                                    },
                                    "id": "c2923742-99bc-48dc-acd0-1236dc728582",
                                    "properties": {},
                                    "type": "Feature",
                                }
                            ],
                            "type": "FeatureCollection",
                        },
                    },
                    "nodegroup_id": "2e3b04c0-95ed-11e8-b68c-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "7e981761-0605-42ec-82bb-db42113daa60",
                },
                {
                    "data": {
                        "318c9e2b-a017-11e8-a36c-0200ec49ad01": [
                            "8c08196e-90bb-4359-b4ca-733861409de6",
                            "118b4e63-4466-494c-94ac-4cb98886c372",
                        ],
                        "ba84cc78-95bd-11e8-b8f5-acde48001122": None,
                        "c386a030-95bd-11e8-bff6-acde48001122": "118b4e63-4466-494c-94ac-4cb98886c372",
                        "d3089738-95bd-11e8-aa23-acde48001122": "118b4e63-4466-494c-94ac-4cb98886c372",
                        "feee2b85-a017-11e8-8460-0200ec49ad01": [
                            "8c08196e-90bb-4359-b4ca-733861409de6",
                            "118b4e63-4466-494c-94ac-4cb98886c372",
                        ],
                    },
                    "nodegroup_id": "ba84cc78-95bd-11e8-b8f5-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "dc342949-661e-4ed0-9234-97f18d9ae483",
                },
                {
                    "data": {
                        "340c4817-95c3-11e8-b9e1-acde48001122": None,
                        "3dcfea07-95c3-11e8-b4da-acde48001122": "3d4ad50d-d855-4e40-8e78-911922977ba8",
                        "4ff64c70-95c3-11e8-8c25-acde48001122": "ad1aa626-7380-4b1c-8133-11fa1fed05eb",
                        "57b9e1a1-a017-11e8-b8c2-0200ec49ad01": [
                            "9561c1ae-0ae8-478c-b465-33ae8f6f27ca",
                            "ccfc0ac3-17b1-4672-8183-e02d419fe133",
                        ],
                    },
                    "nodegroup_id": "340c4817-95c3-11e8-b9e1-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "57ec7d61-e71c-481b-bcad-6ec9a0631dec",
                },
                {
                    "data": {
                        "10fef7c0-a017-11e8-99b0-0200ec49ad01": "2010-10",
                        "5ebe6bc2-95c4-11e8-9dac-acde48001122": "1926-01-06",
                        "d3e98b97-95c3-11e8-a9b2-acde48001122": None,
                    },
                    "nodegroup_id": "d3e98b97-95c3-11e8-a9b2-acde48001122",
                    "parenttile_id": None,
                    "provisionaledits": None,
                    "resourceinstance_id": "075957c4-d97f-4986-8d27-c32b6dec8e62",
                    "sortorder": 0,
                    "tileid": "0c63341c-0663-4c39-b554-df69f0bd7904",
                },
            ],
        }

        payload = JSONSerializer().serialize(test_resource_simple)
        content_type = "application/json"
        self.client.login(username="admin", password="admin")

        # ==POST============================================================================================

        # ==Act : POST resource to database (N.B. resourceid supplied will be overwritten by arches)========
        with captured_stdout():
            resp_post = self.client.post(
                reverse(
                    "resources",
                    kwargs={"resourceid": "075957c4-d97f-4986-8d27-c32b6dec8e62"},
                )
                + "?format=arches-json",
                payload,
                content_type,
            )
        # ==Assert==========================================================================================
        self.assertEqual(resp_post.status_code, 201)  # resource created.
        my_resource = JSONDeserializer().deserialize(
            resp_post.content
        )  # get the resourceinstance returned.
        self.assertEqual(
            my_resource[0]["legacyid"], "I have to push the pram a lot."
        )  # Success, we were returned the right one.
        my_resource_resourceinstanceid = my_resource[0][
            "resourceinstanceid"
        ]  # get resourceinstanceid.
        # ==================================================================================================

        # ==Act : GET confirmation that resource does now exist in database=================================
        resp_get_confirm = self.client.get(
            reverse("resources", kwargs={"resourceid": my_resource_resourceinstanceid})
            + "?format=arches-json"
        )
        # ==Assert==========================================================================================
        self.assertEqual(resp_get_confirm.status_code, 200)  # Success, we got one.
        data_get_confirm = JSONDeserializer().deserialize(resp_get_confirm.content)
        tile = self.get_tile_by_id(
            "39cd6433-370c-471d-85a7-64de182fce6b", data_get_confirm["tiles"]
        )
        self.assertEqual(
            tile["data"]["65f87f4c-95bd-11e8-b7a6-acde48001122"]["en"]["value"],
            "We're knights of the Round Table, we dance whene'er we're able.",
        )  # Success, we got the right one.
        # ==================================================================================================

        # ==Arrange=========================================================================================

        # modify test_resource_simple
        test_resource_simple["tiles"][0]["data"][
            "65f87f4c-95bd-11e8-b7a6-acde48001122"
        ] = {
            "en": {
                "value": "We do routines and chorus scenes with footwork impec-cable..",
                "direction": "ltr",
            }
        }
        test_resource_simple["legacyid"] = (
            "we eat ham and jam and Spam a lot."  # legacyid has a unique index constraint.
        )
        payload_modified = JSONSerializer().serialize(test_resource_simple)

        # ==PUT=============================================================================================

        # ==Act : GET confirmation that resource does not exist in database=================================
        with self.assertRaises(models.ResourceInstance.DoesNotExist) as context:
            with self.assertLogs("django.request", level="ERROR"):
                resp_get = self.client.get(
                    reverse(
                        "resources",
                        kwargs={"resourceid": "075957c4-d97f-4986-8d27-c32b6dec8e62"},
                    )
                    + "?format=arches-json"
                )
        # ==Assert==========================================================================================
        self.assertTrue(
            "Resource matching query does not exist." in str(context.exception)
        )  # Check exception message.
        # ==================================================================================================

        # ==Act : PUT resource changes to database for new resourceinstanceid to create new resource=========
        with captured_stdout():
            resp_put_create = self.client.put(
                reverse(
                    "resources",
                    kwargs={"resourceid": "075957c4-d97f-4986-8d27-c32b6dec8e62"},
                )
                + "?format=arches-json",
                payload_modified,
                content_type,
            )

        # ==Assert==========================================================================================
        self.assertEqual(resp_put_create.status_code, 201)  # resource created.
        resp_put_create_resource = JSONDeserializer().deserialize(
            resp_put_create.content
        )  # get the resourceinstance returned.
        self.assertEqual(
            resp_put_create_resource[0]["legacyid"],
            "we eat ham and jam and Spam a lot.",
        )  # Success, we returned the right one.
        # ==================================================================================================

        # ==Act : GET confirmation that resource does now exist in database=================================
        resp_put_get_confirm = self.client.get(
            reverse(
                "resources",
                kwargs={"resourceid": "075957c4-d97f-4986-8d27-c32b6dec8e62"},
            )
            + "?format=arches-json"
        )
        # ==Assert==========================================================================================
        self.assertEqual(resp_put_get_confirm.status_code, 200)  # Success, we got one.
        data_put_get_confirm = JSONDeserializer().deserialize(
            resp_put_get_confirm.content
        )
        tile = self.get_tile_by_id(
            "39cd6433-370c-471d-85a7-64de182fce6b", data_put_get_confirm["tiles"]
        )
        self.assertEqual(
            tile["data"]["65f87f4c-95bd-11e8-b7a6-acde48001122"]["en"]["value"],
            "We do routines and chorus scenes with footwork impec-cable..",
        )  # Success, we got the right one.
        # ==================================================================================================

        # ==Act : PUT resource changes to database, with invalid URI========================================
        with self.assertLogs("django.request", level="WARNING"):
            resp_put_uri_diff = self.client.put(
                reverse(
                    "resources",
                    kwargs={"resourceid": "001fe587-ad3d-4d0d-a3c9-814028766434"},
                )
                + "?format=arches-json",
                payload_modified,
                content_type,
            )
        # ==Assert==========================================================================================
        self.assertEqual(resp_put_uri_diff.status_code, 400)  # Bad Request.
        # ==================================================================================================

        # ==Arrange=========================================================================================

        # modify resourceinstanceid on modified test_resource_simple to that of initial POST resource.
        test_resource_simple["resourceinstanceid"] = my_resource_resourceinstanceid
        test_resource_simple["legacyid"] = (
            "we sing from the diaphragm a lot."  # legacyid has a unique index constraint.
        )
        payload_modified = JSONSerializer().serialize(test_resource_simple)

        # ==Act : PUT resource changes to initial POST database resource to overwrite=======================
        with captured_stdout():
            resp_put = self.client.put(
                reverse(
                    "resources", kwargs={"resourceid": my_resource_resourceinstanceid}
                )
                + "?format=arches-json",
                payload_modified,
                content_type,
            )

        # ==Assert==========================================================================================
        self.assertEqual(resp_put.status_code, 201)  # resource created.
        data_resp_put_confirm_mod = JSONDeserializer().deserialize(resp_put.content)
        self.assertEqual(
            data_resp_put_confirm_mod[0]["legacyid"],
            "we sing from the diaphragm a lot.",
        )  # Success, we returned the right one.
        # ==================================================================================================

        # ==Act : GET confirmation that resource is now changed in database=================================
        resp_get_confirm_mod = self.client.get(
            reverse("resources", kwargs={"resourceid": my_resource_resourceinstanceid})
            + "?format=arches-json"
        )
        # ==Assert==========================================================================================
        self.assertEqual(resp_get_confirm_mod.status_code, 200)  # Success, we got one.
        data_get_confirm_mod = JSONDeserializer().deserialize(
            resp_get_confirm_mod.content
        )
        tile = self.get_tile_by_id(
            "39cd6433-370c-471d-85a7-64de182fce6b", data_get_confirm_mod["tiles"]
        )
        self.assertEqual(
            tile["data"]["65f87f4c-95bd-11e8-b7a6-acde48001122"]["en"]["value"],
            "We do routines and chorus scenes with footwork impec-cable..",
        )
        # ==================================================================================================

        # ==Act : DELETE resource from database=============================================================
        resp_delete = self.client.delete(
            reverse("resources", kwargs={"resourceid": my_resource_resourceinstanceid})
        )
        # ==Assert==========================================================================================
        self.assertEqual(resp_delete.status_code, 200)  # Success, we got rid of one.
        # ==================================================================================================

        # ==Act : GET confirmation that resource does not exist in database=================================
        with self.assertRaises(models.ResourceInstance.DoesNotExist) as context_del:
            with self.assertLogs("django.request", level="ERROR"):
                resp_get_deleted = self.client.get(
                    reverse(
                        "resources",
                        kwargs={"resourceid": my_resource_resourceinstanceid},
                    )
                    + "?format=arches-json"
                )
        # ==Assert==========================================================================================
        self.assertTrue(
            "Resource matching query does not exist." in str(context_del.exception)
        )  # Check exception message.
        # ==================================================================================================

    def test_get_resource_jsonld_invalid_no_ontology(self):
        # Bypass validation in .save()
        Graph.objects.filter(pk=self.data_type_graph.pk).update(ontology=None)

        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("resources", kwargs={"resourceid": str(self.test_prj_user.pk)})
                + "?format=json-ld"
            )

        self.assertEqual(response.status_code, 400)

    def test_resource_list_filters_instance_permissions(self):
        user = User.objects.get(username="ben")
        self.client.force_login(user)

        for exclusive_set in (False, True):
            listed_resource_ids = []

            def filter_instances(user, search_engine, resources):
                listed_resource_ids.extend(resources)
                return exclusive_set, resources[:1]

            with (
                self.subTest(exclusive_set=exclusive_set),
                patch(
                    "arches.app.views.api.get_filtered_instances",
                    side_effect=filter_instances,
                ),
            ):
                response = self.client.get(reverse("resources", args=[""]))

            self.assertEqual(response.status_code, 200)
            expected_resource_ids = (
                listed_resource_ids[:1] if exclusive_set else listed_resource_ids[1:]
            )
            self.assertEqual(
                [value.rsplit("/", 1)[-1] for value in response.json()["ldp:contains"]],
                expected_resource_ids,
            )

    def test_resource_report_api(self):
        self.client.login(username="admin", password="admin")
        response = self.client.get(
            reverse(
                "api_resource_report",
                args=(str(self.test_prj_user.pk),),
            ),
        )
        self.assertEqual(response.status_code, 200)

    def test_resource_report_api_denies_resource_instance_access(self):
        user = User.objects.get(username="ben")
        self.client.force_login(user)
        url = reverse(
            "api_resource_report",
            args=(str(self.test_prj_user.pk),),
        )

        self.assertEqual(self.client.get(url).status_code, 200)

        assign_perm("no_access_to_resourceinstance", user, self.test_prj_user)
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(url)

        self.assertEqual(response.status_code, 403)

    def test_related_resources_in_resource_report_api(self):
        self.client.login(username="admin", password="admin")
        response = self.client.get(
            reverse(
                "api_resource_report",
                args=(str(self.test_prj_user.pk),),
            ),
        )
        resp = json.loads(response.content)
        detected_relations = 0
        for related_graph_set in resp["related_resources"]:
            if len(related_graph_set["resources"]) > 0:
                detected_relations = len(related_graph_set["resources"])
        self.assertTrue(detected_relations == 1)

    def test_related_resources_api_excludes_unpublished_graphs(self):
        # Make two calls to ensure changes are not cached.
        response = self.client.get(
            reverse(
                "related_resources",
                args=(str(self.test_prj_user.pk),),
            ),
        )
        resp = json.loads(response.content)
        graph_count_before = len(resp["related_resources"]["node_config_lookup"])

        self.data_type_graph.publication = None
        self.data_type_graph.save()

        response2 = self.client.get(
            reverse(
                "related_resources",
                args=(str(self.test_prj_user.pk),),
            ),
        )
        resp2 = json.loads(response2.content)
        graph_count_after = len(resp2["related_resources"]["node_config_lookup"])
        self.assertEqual(graph_count_after, graph_count_before - 1)

    def test_bulk_disambiguated_resource_endpoint(self):
        user = User.objects.get(username="ben")
        self.client.force_login(user)
        response = self.client.get(
            reverse("api_bulk_disambiguated_resource_instance"),
            QUERY_STRING=f"resource_ids={self.non_legacy_resource_instanceid}",
        )
        self.assertTrue(
            response.json()[str(self.non_legacy_resource_instanceid)] is not None
        )

    def test_node_value_endpoint(self):
        user = User.objects.get(username="ben")
        self.client.force_login(user)
        tile = models.TileModel.objects.filter(
            resourceinstance_id=self.non_legacy_resource_instanceid
        ).first()
        nodeid = "f08a3057-95c4-11e8-9761-acde48001122"
        payload = {
            "tileid": (None, str(tile.tileid)),
            "nodeid": (None, nodeid),
            "data": (None, 42),
            "operation": (None, "create"),
        }
        response = self.client.post(
            reverse("api_node_value"),
            payload,
        )
        self.assertEqual(response.status_code, 200)

    def test_tiles_endpoint_get(self):
        user = User.objects.get(username="ben")
        self.client.force_login(user)
        tile = models.TileModel.objects.filter(
            resourceinstance_id=self.non_legacy_resource_instanceid
        ).first()
        response = self.client.get(
            reverse("api_tiles", kwargs={"tileid": str(tile.tileid)})
        )
        self.assertEqual(response.status_code, 200)

    def test_tiles_endpoint_post(self):
        user = User.objects.get(username="admin")
        self.client.force_login(user)
        nodegroupid = "e7364d1e-95c4-11e8-9e7c-acde48001122"
        nodeid = "f08a3057-95c4-11e8-9761-acde48001122"
        resourceid = "a6421f96-0eba-11f1-87e3-469c1cc4c080"
        tileid = "97310030-0eba-11f1-87e3-469c1cc4c080"
        values = json.dumps(
            {
                "tileid": "",
                "data": {
                    nodegroupid: None,
                    nodeid: 55.1,
                },
                "nodegroup_id": nodegroupid,
                "parenttile_id": None,
                "resourceinstance_id": resourceid,
                "sortorder": 0,
                "transaction_id": None,
            }
        )
        payload = {
            "data": values,
        }

        with self.subTest("resource does not exist before post"):
            self.assertFalse(
                models.ResourceInstance.objects.filter(pk=resourceid).exists()
            )

        self.client.post(
            reverse("api_tiles", kwargs={"tileid": tileid}),
            payload,
        )

        with self.subTest("resource is created after first post"):
            self.assertTrue(
                models.ResourceInstance.objects.filter(pk=resourceid).exists()
            )

        new_tileid = str(
            models.ResourceInstance.objects.get(pk=resourceid).tilemodel_set.first().pk
        )

        values = json.dumps(
            {
                "tileid": new_tileid,
                "data": {
                    "e7364d1e-95c4-11e8-9e7c-acde48001122": None,
                    "f08a3057-95c4-11e8-9761-acde48001122": 75,
                },
                "nodegroup_id": nodegroupid,
                "parenttile_id": None,
                "resourceinstance_id": resourceid,
                "sortorder": 0,
                "transaction_id": None,
            }
        )
        payload = {
            "data": values,
        }

        self.client.post(
            reverse("api_tiles", kwargs={"tileid": new_tileid}),
            payload,
        )

        with self.subTest("first related tile has expected nodeid value"):
            self.assertEqual(
                models.ResourceInstance.objects.get(pk=resourceid)
                .tilemodel_set.first()
                .data[nodeid],
                75,
            )

    def test_tiles_endpoint_rejects_resource_reassignment(self):
        user = User.objects.get(username="admin")
        self.client.force_login(user)
        tile = models.TileModel.objects.filter(
            resourceinstance_id=self.non_legacy_resource_instanceid
        ).first()
        original_resource_id = tile.resourceinstance_id
        original_data = tile.data
        other_resource = Resource.objects.create(graph=self.data_type_graph)
        values = json.dumps(
            {
                "tileid": str(tile.tileid),
                "data": {
                    "e7364d1e-95c4-11e8-9e7c-acde48001122": None,
                    "f08a3057-95c4-11e8-9761-acde48001122": 75,
                },
                "nodegroup_id": str(tile.nodegroup_id),
                "parenttile_id": None,
                "resourceinstance_id": str(other_resource.pk),
                "sortorder": tile.sortorder,
                "transaction_id": None,
            }
        )

        with self.assertLogs("arches.app.views.tile", level="ERROR"):
            response = self.client.post(
                reverse("api_tiles", kwargs={"tileid": str(tile.tileid)}),
                {"data": values},
            )

        tile.refresh_from_db()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            json.loads(response.content)["title"],
            "This tile is associated with a different resource",
        )
        self.assertEqual(tile.resourceinstance_id, original_resource_id)
        self.assertEqual(tile.data, original_data)
        self.assertFalse(other_resource.tilemodel_set.exists())

    def test_tiles_endpoint_request_body(self):
        user = User.objects.get(username="admin")
        self.client.force_login(user)
        nodegroupid = "e7364d1e-95c4-11e8-9e7c-acde48001122"
        nodeid = "f08a3057-95c4-11e8-9761-acde48001122"
        resourceid = "c11d5814-1746-11f1-bb2a-469c1cc4c080"
        tileid = "869aaa14-1752-11f1-bb2a-469c1cc4c080"
        values = json.dumps(
            {
                "tileid": "",
                "data": {
                    nodegroupid: None,
                    nodeid: 55.1,
                },
                "nodegroup_id": nodegroupid,
                "parenttile_id": None,
                "resourceinstance_id": resourceid,
                "sortorder": 0,
                "transaction_id": None,
            }
        )

        with self.subTest("resource does not exist before post"):
            self.assertFalse(
                models.ResourceInstance.objects.filter(pk=resourceid).exists()
            )

        self.client.post(
            reverse("api_tiles", kwargs={"tileid": tileid}),
            content_type="application/json",
            data=values,
        )

        with self.subTest("resource is created after first post"):
            self.assertTrue(
                models.ResourceInstance.objects.filter(pk=resourceid).exists()
            )


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
)
class SearchExportAPITests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.password = "pass:word:1"
        cls.exporter = User.objects.create_user("exporter", password=cls.password)
        Group.objects.get_or_create(name="Resource Exporter")[0].user_set.add(
            cls.exporter
        )
        cls.plain_user = User.objects.create_user("plain", password=cls.password)

    def setUp(self):
        cache.clear()
        self.url = reverse("api_export_results")
        self.params = {"format": "geojson", "total": 1}

    def tearDown(self):
        cache.clear()

    def get(self, username=None, password=None, header=None):
        if username is not None:
            token = b64encode(f"{username}:{password}".encode()).decode()
            header = f"Basic {token}"
        extra = {"HTTP_AUTHORIZATION": header} if header is not None else {}
        with patch(
            "arches.app.search.search_export.SearchResultsExporter.export",
            return_value=({}, {}),
        ):
            return self.client.get(self.url, self.params, **extra)

    def test_anonymous_forbidden(self):
        # migration 8010 adds the anonymous user to the group by default
        User.objects.get(username="anonymous").groups.remove(
            Group.objects.get(name="Resource Exporter")
        )
        self.assertEqual(self.get().status_code, 403)

    def test_anonymous_in_exporter_group_allowed(self):
        self.assertEqual(self.get().status_code, 200)

    def test_non_exporter_forbidden(self):
        self.assertEqual(self.get("plain", self.password).status_code, 403)

    def test_exporter_allowed_with_colon_in_password(self):
        self.assertEqual(self.get("exporter", self.password).status_code, 200)

    def test_wrong_password_unauthorized(self):
        self.assertEqual(self.get("exporter", "nope").status_code, 401)

    def test_malformed_headers_unauthorized(self):
        for header in (
            "Basic",
            "Basic !!!notbase64",
            "Basic " + b64encode(b"nocolon").decode(),
        ):
            with self.subTest(header=header):
                self.assertEqual(self.get(header=header).status_code, 401)

    def test_rate_limited_per_username(self):
        limit = int(settings.RATE_LIMIT.split("/")[0])
        for _ in range(limit):
            self.assertEqual(self.get("exporter", "nope").status_code, 401)
        self.assertEqual(self.get("exporter", self.password).status_code, 429)
        self.assertEqual(self.get("plain", self.password).status_code, 403)

    def test_valid_requests_not_rate_limited(self):
        limit = int(settings.RATE_LIMIT.split("/")[0])
        for _ in range(limit + 3):
            self.assertEqual(self.get("exporter", self.password).status_code, 200)


class ImagesAPITests(ArchesTestCase):
    graph_fixtures = ["All_Datatypes"]
    graph_id = "d71a8f56-987f-4fd1-87b5-538378740f15"
    nodegroup_id = node_id = "1d1bfbea-c8bf-11ed-bf64-0242ac130009"
    file_id = "64d698ae-9c5f-433c-967a-f037261dc369"
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff"
        b"\xff?\x00\x05\xfe\x02\xfe\xa7\x9d\x81\x81\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        add_users()
        resource = Resource.objects.create(graph_id=cls.graph_id)
        cls.tile = models.TileModel.objects.create(
            nodegroup_id=cls.nodegroup_id,
            resourceinstance=resource,
            data={
                cls.node_id: [
                    {"file_id": cls.file_id, "name": "a.png", "url": "", "size": 0}
                ]
            },
        )
        cls.url = reverse("images")

    def tearDown(self):
        for image_file in models.File.objects.all():
            image_file.path.delete(save=False)

    def upload(self, username=None, **overrides):
        if username:
            self.client.login(username=username, password="Test12345!")
        else:
            self.client.logout()
        payload = {
            "tileid": str(self.tile.pk),
            "nodeid": self.node_id,
            "file_id": self.file_id,
            "file_name": "a.png",
            "data": SimpleUploadedFile("a.png", self.png, content_type="image/png"),
        }
        payload.update(overrides)
        return self.client.post(self.url, payload)

    def test_anonymous_rejected(self):
        self.assertEqual(self.upload().status_code, 401)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_user_without_edit_permission_rejected(self):
        User.objects.create_user(username="nobody", password="Test12345!")
        self.assertEqual(self.upload("nobody").status_code, 403)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_file_not_in_tile_rejected_and_existing_file_untouched(self):
        other_id = str(uuid.uuid4())
        existing = models.File.objects.create(fileid=other_id)
        existing.path.save("orig.png", ContentFile(b"original"))
        original_path = existing.path.name
        response = self.upload("ben", file_id=other_id)
        self.assertEqual(response.status_code, 400)
        existing.refresh_from_db()
        self.assertEqual(existing.path.name, original_path)
        self.assertEqual(existing.path.read(), b"original")

    def test_disallowed_file_type_rejected(self):
        response = self.upload(
            "ben",
            file_name="a.exe",
            data=SimpleUploadedFile("a.exe", b"MZ\x90\x00\x03"),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_extension_must_be_allowed_and_match_content(self):
        for name in ("a.html", "a.jpg"):
            response = self.upload(
                "ben",
                file_name=name,
                data=SimpleUploadedFile(name, self.png),
            )
            self.assertEqual(response.status_code, 400, name)
            self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())
        with override_settings(FILE_TYPE_CHECKING=None):
            response = self.upload("ben", file_name="a.html")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_extension_case_insensitive(self):
        self.assertEqual(self.upload("ben", file_name="a.PNG").status_code, 200)

    def test_editor_can_upload(self):
        self.assertEqual(self.upload("ben").status_code, 200)
        image_file = models.File.objects.get(pk=self.file_id)
        self.assertEqual(image_file.tile_id, self.tile.pk)
        self.tile.refresh_from_db()
        entry = self.tile.data[self.node_id][0]
        self.assertEqual(entry["url"], image_file.path.url)
        self.assertEqual(entry["size"], len(self.png))

    def test_editor_can_upload_to_provisional_entry(self):
        ben = User.objects.get(username="ben")
        provisional = {"file_id": self.file_id, "name": "a.png", "url": "", "size": 0}
        tile = models.TileModel.objects.get(pk=self.tile.pk)
        original_data = tile.data
        tile.data = {self.node_id: []}
        tile.provisionaledits = {
            str(ben.pk): {
                "value": {self.node_id: [provisional]},
                "action": "create",
                "status": "review",
            }
        }
        tile.save()
        self.assertEqual(self.upload("ben").status_code, 200)
        tile.refresh_from_db()
        entry = tile.provisionaledits[str(ben.pk)]["value"][self.node_id][0]
        self.assertEqual(entry["size"], len(self.png))
        self.assertTrue(entry["url"])
        self.assertEqual(tile.data, {self.node_id: []})
        self.assertNotEqual(tile.data, original_data)
