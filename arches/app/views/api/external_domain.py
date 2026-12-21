import logging

from django.utils.translation import gettext as _

from arches.app.datatypes.abstract.external_domain import BaseExternalDomainDataType
from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.utils.response import JSONErrorResponse, JSONResponse
from arches.app.views.api import APIBase

logger = logging.getLogger(__name__)


class ExternalDomainOptions(APIBase):
    """Return ``[{id, text}]`` option pairs for any external-domain datatype.

    Only datatypes that subclass ``BaseExternalDomainDataType`` are supported.
    """

    def get(self, request, datatype):
        try:
            instance = DataTypeFactory().get_instance(datatype)
        except KeyError:
            return JSONErrorResponse(message=_("Datatype not found"), status=404)
        except Exception:
            logger.exception("Could not load datatype %s", datatype)
            return JSONErrorResponse(message=_("Could not load datatype"), status=500)

        if not isinstance(instance, BaseExternalDomainDataType):
            return JSONErrorResponse(message=_("Datatype not supported"), status=400)
        if not instance.user_can_read_options(request.user):
            return JSONErrorResponse(message=_("Permission denied"), status=403)

        queryset = instance.filter_options_for_user(
            instance.get_options_queryset(), request.user
        )
        options = [
            {
                "id": instance.get_option_id(record),
                "text": instance.get_option_display(record),
            }
            for record in queryset
        ]
        return JSONResponse({"options": options})
