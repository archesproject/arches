from unittest import mock

from django.urls import reverse

from arches.app.datatypes.datatypes import LanguageDataType
from arches.app.models.models import Language

from tests.base_test import ArchesTestCase


class ExternalDomainOptionsAPITest(ArchesTestCase):
    def get_options(self, datatype):
        return self.client.get(
            reverse("api_external_domain_options", kwargs={"datatype": datatype})
        )

    def test_unsupported_datatype_returns_json_error(self):
        response = self.get_options("string")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Datatype not supported")

    def test_unknown_datatype_returns_not_found_without_logging(self):
        with self.assertNoLogs("arches.app.views.api.external_domain"):
            response = self.get_options("not-a-datatype")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["message"], "Datatype not found")

    def test_user_without_option_access_is_denied(self):
        with mock.patch.object(
            LanguageDataType, "user_can_read_options", return_value=False
        ):
            response = self.get_options("language")
        self.assertEqual(response.status_code, 403)

    def test_options_are_filtered_for_user(self):
        language = Language.objects.first()
        with mock.patch.object(
            LanguageDataType,
            "filter_options_for_user",
            lambda self, queryset, user: queryset.filter(pk=language.pk),
        ):
            response = self.get_options("language")
        self.assertEqual(
            response.json()["options"], [{"id": language.code, "text": language.name}]
        )
