import uuid

from django.db import connections
from django.test import TestCase
from unittest.mock import patch
from django.contrib.auth.models import User
from arches.app.utils.update_resource_instance_data_based_on_graph_diff import (
    resource_instance_data_update_in_progress,
    update_resource_instance_data_based_on_graph_diff,
)


class UpdateResourceInstanceDataBasedOnGraphDiffTest(TestCase):

    @patch(
        "arches.app.utils.task_management.check_if_celery_available", return_value=True
    )
    @patch(
        "arches.app.tasks.update_resource_instance_data_based_on_graph_diff.apply_async"
    )
    def test_update_resource_instance_data_task_scheduled(
        self, mock_apply_async, mock_check_celery
    ):
        publication_id = uuid.uuid4()
        user = User.objects.create_user("testuser")

        with self.captureOnCommitCallbacks(execute=True):
            update_resource_instance_data_based_on_graph_diff(publication_id, user)

        mock_check_celery.assert_called_once()
        mock_apply_async.assert_called_once_with((publication_id, user.pk, None))

    @patch(
        "arches.app.utils.task_management.check_if_celery_available", return_value=False
    )
    def test_update_resource_instance_data_celery_not_available(
        self, mock_check_celery
    ):
        user = User.objects.create_user("testuser")

        with self.assertRaises(Exception) as context:
            update_resource_instance_data_based_on_graph_diff(uuid.uuid4(), user)

        self.assertEqual(
            str(context.exception),
            "Celery is not available. Please check your configuration.",
        )
        mock_check_celery.assert_called_once()

    def test_update_in_progress_while_another_connection_holds_the_graph_lock(self):
        graph_id = uuid.uuid4()
        worker_connection = connections.create_connection("default")
        with worker_connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", [str(graph_id)])

        self.assertTrue(resource_instance_data_update_in_progress(graph_id))
        worker_connection.close()
        self.assertFalse(resource_instance_data_update_in_progress(graph_id))
