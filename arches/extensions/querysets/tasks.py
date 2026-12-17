import logging
from arches.app.models.resource import Resource
from celery import shared_task
from django.utils.translation import gettext as _


@shared_task
def index_resource(resource_id):
    logger = logging.getLogger(__name__)
    try:
        resource = Resource.objects.filter(pk=resource_id).get()
        resource.index()
    except Resource.DoesNotExist:
        logger.error(
            _("Resource with id {resource_id} does not exist.").format(
                resource_id=resource_id
            )
        )
    except Exception as e:
        logger.error(
            _("Error indexing resource {resource_id}: {error}").format(
                resource_id=resource_id, error=e
            )
        )
