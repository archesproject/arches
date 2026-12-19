from django.db import connection, transaction

import arches.app.utils.task_management as task_management
import arches.app.tasks as tasks


def update_resource_instance_data_based_on_graph_diff(
    publication_id, user, from_publication_id=None
):
    if task_management.check_if_celery_available():
        transaction.on_commit(
            lambda: tasks.update_resource_instance_data_based_on_graph_diff.apply_async(
                (publication_id, user.pk, from_publication_id),
            )
        )
    else:
        raise task_management.CeleryNotAvailableError()


def resource_instance_data_update_in_progress(graph_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(hashtext(%s))", [str(graph_id)])
        if cursor.fetchone()[0]:
            cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", [str(graph_id)])
            return False
    return True
