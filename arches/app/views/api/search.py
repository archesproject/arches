from base64 import b64decode
from binascii import Error as B64Error
from http import HTTPStatus

from django.contrib.auth import authenticate
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_variables
from django.views.generic import View
from django_ratelimit.core import get_usage, is_ratelimited
from django.utils.decorators import method_decorator

from arches.app.models.system_settings import settings
from arches.app.search.components.base import SearchFilterFactory
from arches.app.utils.decorators import requires_elasticsearch
from arches.app.utils.permission_backend import group_required
from arches.app.utils.response import JSONErrorResponse, JSONResponse
from arches.app.views.api import APIBase


@method_decorator(requires_elasticsearch, name="dispatch")
class SearchExport(View):
    @sensitive_variables("request_auth", "user_cred", "password")
    def get(self, request):
        from arches.app.search.search_export import SearchResultsExporter

        total = int(request.GET.get("total", 0))
        download_limit = settings.SEARCH_EXPORT_IMMEDIATE_DOWNLOAD_THRESHOLD
        format = request.GET.get("format", "tilecsv")
        report_link = request.GET.get("reportlink", False)
        if "HTTP_AUTHORIZATION" in request.META:
            request_auth = request.META["HTTP_AUTHORIZATION"].split()
            if request_auth and request_auth[0].lower() == "basic":
                try:
                    user_cred = b64decode(request_auth[1]).decode().split(":", 1)
                    username, password = user_cred
                except (IndexError, ValueError, B64Error):
                    return JSONErrorResponse(status=HTTPStatus.UNAUTHORIZED)
                limit_args = {
                    "group": "api_search_export",
                    "key": lambda group, req: username,
                    "rate": settings.RATE_LIMIT,
                }
                usage = get_usage(request, increment=False, **limit_args)
                if usage and usage["count"] >= usage["limit"]:
                    return JSONErrorResponse(status=HTTPStatus.TOO_MANY_REQUESTS)
                user = authenticate(username=username, password=password)
                if user is None:
                    is_ratelimited(request, increment=True, **limit_args)
                    return JSONErrorResponse(status=HTTPStatus.UNAUTHORIZED)
                request.user = user
        if not group_required(request.user, "Resource Exporter"):
            return JSONErrorResponse(status=HTTPStatus.FORBIDDEN)
        exporter = SearchResultsExporter(search_request=request)
        export_files, export_info = exporter.export(format, report_link)
        if format == "geojson" and total <= download_limit:
            if settings.EXPORT_DATA_FIELDS_IN_CARD_ORDER:
                response = JSONResponse(export_files, sort_keys=False)
            else:
                response = JSONResponse(export_files)
            return response
        return JSONErrorResponse(status=404)


class SearchComponentData(APIBase):
    def get(self, request, componentname):
        search_filter_factory = SearchFilterFactory(request)
        search_filter = search_filter_factory.get_filter(componentname)
        if search_filter:
            return JSONResponse(search_filter.view_data())
        return JSONErrorResponse(status=404)
