import json
import logging
from http import HTTPStatus

from django.db import connections
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.contrib.auth.models import Group, User
from django.test import Client
from unittest.mock import patch, MagicMock
from arches.app.models import models
from arches.app.models.graph import Graph
from arches.app.views.graph import GraphPublicationView


class GraphPublicationViewTests(TestCase):

    def setUp(self):
        logging.getLogger("django.request").setLevel(logging.CRITICAL)

        self.client = Client()
        self.user = User.objects.create_user("testuser")
        self.user.groups.add(Group.objects.get(name="Graph Editor"))
        self.client.force_login(self.user)
        self.graph = Graph.objects.create_graph()
        self.graph.delete_draft_graph()

    @patch("arches.app.views.graph.update_resource_instance_data_based_on_graph_diff")
    @patch("arches.app.models.graph.Graph.promote_draft_graph_to_active_graph")
    @patch("arches.app.models.graph.Graph.publish")
    def test_publish_graph_updating_resource_instance_data(
        self,
        mock_publish,
        mock_update,
        mock_update_resource_instance_data,
    ):
        url = reverse("publish_graph", args=[self.graph.pk])
        data = {"notes": "Some notes", "shouldUpdateResourceInstanceData": True}
        response = self.client.post(url, data, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        mock_update.assert_called_once()
        mock_publish.assert_called_once_with(notes="Some notes", user=self.user)
        mock_update_resource_instance_data.assert_called_once_with(
            publication_id=self.graph.publication_id,
            user=self.user,
            from_publication_id=self.graph.publication_id,
        )

    @patch("arches.app.views.graph.update_resource_instance_data_based_on_graph_diff")
    @patch("arches.app.models.graph.Graph.promote_draft_graph_to_active_graph")
    @patch("arches.app.models.graph.Graph.publish")
    def test_publish_graph_without_updating_resource_instance_data(
        self,
        mock_publish,
        mock_update,
        mock_update_resource_instance_data,
    ):
        url = reverse("publish_graph", args=[self.graph.pk])
        data = {"notes": "Some notes", "shouldUpdateResourceInstanceData": False}
        response = self.client.post(url, data, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        mock_update.assert_called_once()
        mock_publish.assert_called_once_with(notes="Some notes", user=self.user)
        mock_update_resource_instance_data.assert_not_called()

    @patch(
        "arches.app.utils.task_management.check_if_celery_available", return_value=True
    )
    @patch(
        "arches.app.tasks.update_resource_instance_data_based_on_graph_diff.apply_async"
    )
    def test_update_resources_queues_the_task_for_the_live_version(
        self, mock_apply_async, mock_check_celery
    ):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("update_resource_instance_data", args=[self.graph.pk])
            )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        mock_apply_async.assert_called_once_with(
            (self.graph.publication_id, self.user.pk, None)
        )

    def test_update_resources_is_refused_while_an_update_runs(self):
        worker_connection = connections.create_connection("default")
        with worker_connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_lock(hashtext(%s))", [str(self.graph.pk)]
            )

        response = self.client.post(
            reverse("update_resource_instance_data", args=[self.graph.pk])
        )
        worker_connection.close()

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)

    @patch(
        "arches.app.utils.task_management.check_if_celery_available",
        return_value=False,
    )
    def test_update_resources_without_celery(self, mock_check_celery):
        response = self.client.post(
            reverse("update_resource_instance_data", args=[self.graph.pk])
        )

        self.assertEqual(response.status_code, HTTPStatus.INTERNAL_SERVER_ERROR)
        self.assertEqual(response.json()["title"], "Celery Not Available")

    @patch("arches.app.views.graph.logger")
    @patch("arches.app.views.graph.Graph.objects.get")
    def test_publish_graph_exception(self, mock_get_graph, mock_logger):
        mock_graph = MagicMock(spec=Graph)
        mock_graph.pk = self.graph.pk

        mock_graph.promote_draft_graph_to_active_graph.side_effect = Exception(
            "Test exception"
        )
        mock_graph.publish = MagicMock()
        mock_get_graph.return_value = mock_graph

        url = reverse("publish_graph", args=[self.graph.pk])
        data = {"notes": "Some notes", "shouldUpdateResourceInstanceData": True}
        response = self.client.post(url, data, content_type="application/json")

        self.assertEqual(response.status_code, 500)
        mock_logger.exception.assert_called_once()

        self.assertDictEqual(
            response.json(),
            {
                "message": "Please contact your administrator if issue persists",
                "status": "false",
                "success": False,
                "title": "Unable to process publication",
            },
        )

    @patch("arches.app.models.graph.Graph.create_draft_graph")
    def test_revert_graph(self, mock_create_draft_graph):
        url = reverse("revert_graph", args=[self.graph.pk])
        response = self.client.post(url, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        mock_create_draft_graph.assert_called_once()
        self.assertEqual(
            response.json()["message"],
            "The graph has been reverted. Please click the OK button to reload the page.",
        )

    @patch("arches.app.models.graph.Graph.create_draft_graph")
    @patch("arches.app.views.graph.logger")
    def test_revert_graph_exception(self, mock_logger, mock_create_draft_graph):
        mock_create_draft_graph.side_effect = Exception("Test exception")

        url = reverse("revert_graph", args=[self.graph.pk])
        response = self.client.post(url, content_type="application/json")

        self.assertEqual(response.status_code, 500)
        mock_logger.exception.assert_called_once()

        self.assertDictEqual(
            response.json(),
            {
                "message": "Please contact your administrator if issue persists",
                "status": "false",
                "success": False,
                "title": "Unable to revert changes",
            },
        )

    @patch("arches.app.models.graph.Graph.update_published_graphs")
    def test_update_published_graphs(
        self,
        mock_update_published_graphs,
    ):
        url = reverse("update_published_graphs", args=[self.graph.pk])
        data = {"notes": "Some notes"}
        response = self.client.post(url, data, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        mock_update_published_graphs.assert_called_once_with(
            notes="Some notes", user=self.user
        )
        self.assertEqual(
            response.json()["message"],
            "The published graphs have been successfully updated.",
        )

    @patch("arches.app.models.graph.Graph.update_published_graphs")
    @patch("arches.app.views.graph.logger")
    def test_update_published_graphs_exception(
        self, mock_logger, mock_update_published_graphs
    ):
        mock_update_published_graphs.side_effect = Exception("Test exception")

        url = reverse("update_published_graphs", args=[self.graph.pk])
        data = {"notes": "Some notes"}
        response = self.client.post(url, data, content_type="application/json")

        self.assertEqual(response.status_code, 500)
        mock_logger.exception.assert_called_once()

        self.assertDictEqual(
            response.json(),
            {
                "message": "Please contact your administrator if issue persists",
                "status": "false",
                "success": False,
                "title": "Unable to update published graphs",
            },
        )

    @patch("arches.app.models.graph.Graph.restore_state_from_serialized_graph")
    @patch("arches.app.models.models.PublishedGraph.objects.get")
    def test_restore_state_from_serialized_graph(
        self, mock_get_published_graph, mock_restore_state
    ):
        mock_get_published_graph.return_value = MagicMock(
            serialized_graph="serialized_graph"
        )

        url = reverse("restore_state_from_serialized_graph", args=[self.graph.pk])
        response = self.client.post(url, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        mock_get_published_graph.assert_called_once()
        mock_restore_state.assert_called_once_with("serialized_graph")
        self.assertEqual(
            response.json()["message"], "The graph has been successfully restored."
        )

    @patch("arches.app.models.graph.Graph.restore_state_from_serialized_graph")
    @patch("arches.app.models.models.PublishedGraph.objects.get")
    @patch("arches.app.views.graph.logger")
    def test_restore_state_from_serialized_graph_exception(
        self, mock_logger, mock_get_published_graph, mock_restore_state
    ):
        mock_restore_state.side_effect = Exception("Test exception")

        url = reverse("restore_state_from_serialized_graph", args=[self.graph.pk])
        response = self.client.post(url, content_type="application/json")

        self.assertEqual(response.status_code, 500)
        mock_logger.exception.assert_called_once()
        self.assertDictEqual(
            response.json(),
            {
                "message": "Please contact your administrator if issue persists",
                "status": "false",
                "success": False,
                "title": "Unable to process publication",
            },
        )


class ModelHistoryViewTests(TestCase):

    def setUp(self):
        logging.getLogger("django.request").setLevel(logging.CRITICAL)

        self.client = Client()
        self.user = User.objects.create_user("testuser")
        self.user.groups.add(Group.objects.get(name="Graph Editor"))
        self.client.force_login(self.user)
        self.graph = Graph.objects.create_graph()

    def test_restore_refused_while_draft_has_unpublished_changes(self):
        draft_graph = self.graph.get_draft_graph()
        models.GraphModel.objects.filter(pk=draft_graph.pk).update(
            has_unpublished_changes=True
        )

        url = reverse("update_published_graph", args=[self.graph.pk])
        response = self.client.post(
            url,
            json.dumps(str(self.graph.publication_id)),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(models.GraphModel.objects.filter(pk=draft_graph.pk).exists())

    def test_deleting_the_current_version_is_refused(self):
        url = reverse("delete_published_graph", args=[self.graph.pk])
        response = self.client.delete(
            url,
            json.dumps(str(self.graph.publication_id)),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(
            models.GraphXPublishedGraph.objects.filter(
                pk=self.graph.publication_id
            ).exists()
        )

    def test_deleting_a_version_resources_are_saved_under_is_refused(self):
        graph = Graph.objects.create_graph(is_resource=True)
        older_publication_id = graph.publication_id
        models.ResourceInstance.objects.create(graph_id=graph.pk)
        Graph.objects.get(pk=graph.pk).publish()

        response = self.client.delete(
            reverse("delete_published_graph", args=[graph.pk]),
            json.dumps(str(older_publication_id)),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(
            models.GraphXPublishedGraph.objects.filter(pk=older_publication_id).exists()
        )

    def test_history_shows_an_update_in_progress_while_one_runs(self):
        url = reverse("model_history", args=[self.graph.pk])
        worker_connection = connections.create_connection("default")
        with worker_connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_lock(hashtext(%s))", [str(self.graph.pk)]
            )

        self.assertTrue(
            self.client.get(url).context["resource_instance_data_update_in_progress"]
        )
        worker_connection.close()
        self.assertFalse(
            self.client.get(url).context["resource_instance_data_update_in_progress"]
        )

    def test_restore_keeps_live_settings_without_rewriting_other_languages(self):
        older_publication_id = self.graph.publication_id
        german_snapshot = models.PublishedGraph.objects.get(
            publication_id=older_publication_id, language="de"
        )
        german_snapshot.serialized_graph["description"] = "Beschreibung"
        german_snapshot.save()
        models.GraphModel.objects.filter(pk=self.graph.pk).update(slug="renamed_graph")
        Graph.objects.get(pk=self.graph.pk).publish()
        function_x_graph = models.FunctionXGraph.objects.create(
            graph_id=self.graph.pk, function=models.Function.objects.first(), config={}
        )

        response = self.client.post(
            reverse("update_published_graph", args=[self.graph.pk]),
            json.dumps(str(older_publication_id)),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(
            models.GraphModel.objects.get(pk=self.graph.pk).slug, "renamed_graph"
        )
        self.assertTrue(
            models.FunctionXGraph.objects.filter(pk=function_x_graph.pk).exists()
        )
        german_snapshot.refresh_from_db()
        self.assertEqual(
            german_snapshot.serialized_graph["description"], "Beschreibung"
        )
        self.assertEqual(german_snapshot.serialized_graph["slug"], "renamed_graph")

    def test_history_counts_out_of_date_resources(self):
        graph = Graph.objects.create_graph(is_resource=True)
        older_publication_id = graph.publication_id
        Graph.objects.get(pk=graph.pk).publish()
        models.ResourceInstance.objects.create(graph_id=graph.pk)
        unstamped_resource_instance = models.ResourceInstance.objects.create(
            graph_id=graph.pk
        )
        models.ResourceInstance.objects.filter(
            pk=unstamped_resource_instance.pk
        ).update(graph_publication=None)
        models.GraphModel.objects.filter(pk=graph.pk).update(
            publication_id=older_publication_id
        )

        response = self.client.get(reverse("model_history", args=[graph.pk]))

        self.assertEqual(response.context["outdated_resource_instance_count"], 2)
        self.assertEqual(response.context["newer_resource_instance_count"], 1)

    def test_node_changes_for_the_draft_and_for_a_version(self):
        url = reverse("graph_node_changes", args=[self.graph.pk])

        draft_response = self.client.get(url)
        version_response = self.client.get(
            url, {"publication_id": str(self.graph.publication_id)}
        )

        no_changes = {
            "removed": {"branches": [], "nodes": []},
            "added": {"branches": [], "nodes": []},
        }
        self.assertEqual(draft_response.json(), no_changes)
        self.assertEqual(version_response.json(), no_changes)


class NodeChangesTests(SimpleTestCase):
    def graph_rows(self, nodes, nodegroups):
        return (
            [
                {
                    "nodeid": node_id,
                    "name": name,
                    "nodegroup_id": nodegroup_id,
                    "istopnode": parent_id is None,
                }
                for node_id, name, nodegroup_id, parent_id in nodes
            ],
            [
                {"domainnode_id": parent_id, "rangenode_id": node_id}
                for node_id, _name, _nodegroup_id, parent_id in nodes
                if parent_id
            ],
            [
                {"nodegroupid": nodegroup_id, "parentnodegroup_id": parent_id}
                for nodegroup_id, parent_id in nodegroups
            ],
        )

    def test_lists_removed_and_added_branches_by_path(self):
        live_nodes = GraphPublicationView.get_nodes_by_key(
            *self.graph_rows(
                [
                    ("root", "Root", None, None),
                    ("a", "Name", "a", "root"),
                    ("a2", "Note", "a", "a"),
                    ("e", "Name Type", "e", "a"),
                    ("e1", "Language", "e", "e"),
                    ("e2", "Script", "e", "e"),
                    ("b", "Production", "b", "root"),
                    ("b1", "Date", "b", "b"),
                    ("c", "Event", "c", "b"),
                    ("c1", "Place", "c", "c"),
                ],
                [("a", None), ("e", "a"), ("b", None), ("c", "b")],
            )
        )
        draft_nodes = GraphPublicationView.get_nodes_by_key(
            *self.graph_rows(
                [
                    ("draft-root", "Root", None, None),
                    ("draft-a", "Name", "draft-a", "draft-root"),
                    ("d", "Acquisition", "d", "draft-root"),
                    ("d1", "Source", "d", "d"),
                    ("draft-a2", "Note", "d", "d"),
                ],
                [("draft-a", None), ("d", None)],
            ),
            source_ids={"draft-root": "root", "draft-a": "a", "draft-a2": "a2"},
        )

        removed = GraphPublicationView.get_node_change_labels(
            {key: node for key, node in live_nodes.items() if key not in draft_nodes}
        )
        added = GraphPublicationView.get_node_change_labels(
            {key: node for key, node in draft_nodes.items() if key not in live_nodes}
        )

        self.assertEqual(
            removed,
            {
                "branches": ["Name Type (3 nodes), under Name", "Production (4 nodes)"],
                "nodes": ["Note, under Name"],
            },
        )
        self.assertEqual(added, {"branches": ["Acquisition (3 nodes)"], "nodes": []})
