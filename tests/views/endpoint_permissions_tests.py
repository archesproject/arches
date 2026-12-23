import json
from unittest import mock

from django.contrib.auth.models import Group, User
from guardian.shortcuts import assign_perm
from django.http import HttpResponse
from django.test.client import Client
from django.urls import reverse

from arches.app.models import models
from arches.app.views.api import kibana
from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.views.endpoint_permissions_tests --settings="tests.test_settings"

DENIED = (302, 401, 403)


class EndpointPermissionTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "Test12345!"
        cls.plain_user = User.objects.create_user("plain_user", password=cls.password)
        cls.editor = User.objects.create_user("editor_user", password=cls.password)
        cls.editor.groups.add(Group.objects.get(name="Resource Editor"))
        cls.rdm_admin = User.objects.create_user("rdm_user", password=cls.password)
        cls.rdm_admin.groups.add(Group.objects.get(name="RDM Administrator"))

    def client_for(self, username=None):
        client = Client(enforce_csrf_checks=False)
        if username:
            client.login(username=username, password=self.password)
        return client

    def test_anonymous_and_plain_users_cannot_delete_manifest(self):
        url = reverse("manifest_manager")
        body = json.dumps({"manifest": "http://example.com/nope"})
        for username in (None, "plain_user"):
            response = self.client_for(username).delete(
                url, body, content_type="application/json"
            )
            self.assertIn(response.status_code, DENIED, username)

    def test_anonymous_and_plain_users_cannot_post_manifest(self):
        url = reverse("manifest_manager")
        for username in (None, "plain_user"):
            response = self.client_for(username).post(url, {})
            self.assertIn(response.status_code, DENIED, username)

    def test_user_with_plugin_permission_can_reach_manifest_manager(self):
        plugin = models.Plugin.objects.get(slug="image-service-manager")
        group = Group.objects.create(name="image_managers")
        group.user_set.add(self.plain_user)
        assign_perm("view_plugin", group, plugin)
        User.objects.create_superuser("root_user", password=self.password)
        for username in ("plain_user", "root_user"):
            with mock.patch.object(models.IIIFManifest.objects, "get") as get_manifest:
                response = self.client_for(username).delete(
                    reverse("manifest_manager"),
                    json.dumps({"manifest": "http://example.com/nope"}),
                    content_type="application/json",
                )
            get_manifest.assert_called_once()
            self.assertEqual(response.status_code, 200, username)

    def test_missing_plugin_row_is_denied_not_500(self):
        models.Plugin.objects.filter(slug="image-service-manager").delete()
        User.objects.create_superuser("root_user", password=self.password)
        for username in (None, "plain_user", "root_user"):
            response = self.client_for(username).post(reverse("manifest_manager"), {})
            self.assertIn(response.status_code, DENIED, username)

    def test_anonymous_and_plain_users_cannot_import_from_sparql_endpoint(self):
        url = reverse(
            "from_sparql_endpoint",
            kwargs={"conceptid": "00000000-0000-0000-0000-000000000001"},
        )
        body = json.dumps(
            {"model": {"nodetype": "ConceptScheme"}, "endpoint": "x", "ids": []}
        )
        for username in (None, "plain_user", "editor_user"):
            with mock.patch(
                "arches.app.views.concept.get_sparql_providers"
            ) as providers:
                response = self.client_for(username).post(
                    url, body, content_type="application/json"
                )
            self.assertIn(response.status_code, DENIED, username)
            providers.assert_not_called()

    def test_anonymous_and_plain_users_cannot_search_sparql_endpoint(self):
        url = reverse("search_sparql_endpoint")
        for username in (None, "plain_user", "editor_user"):
            with mock.patch(
                "arches.app.views.concept.get_sparql_providers"
            ) as providers:
                response = self.client_for(username).get(
                    url, {"endpoint": "x", "terms": "y"}
                )
            self.assertIn(response.status_code, DENIED, username)
            providers.assert_not_called()

    def test_rdm_administrator_can_search_sparql_endpoint(self):
        provider = mock.Mock()
        provider.search_for_concepts.return_value = {"hits": []}
        with mock.patch(
            "arches.app.views.concept.get_sparql_providers", return_value=provider
        ):
            response = self.client_for("rdm_user").get(
                reverse("search_sparql_endpoint"), {"endpoint": "x", "terms": "y"}
            )
        self.assertEqual(response.status_code, 200)

    def test_sparql_import_error_returns_500_without_details(self):
        provider = mock.Mock()
        provider.get_concepts.side_effect = Exception("boom")
        url = reverse(
            "from_sparql_endpoint",
            kwargs={"conceptid": "00000000-0000-0000-0000-000000000001"},
        )
        body = json.dumps(
            {"model": {"nodetype": "ConceptScheme"}, "endpoint": "x", "ids": []}
        )
        with (
            mock.patch(
                "arches.app.views.concept.get_sparql_providers", return_value=provider
            ),
            self.assertLogs("arches.app.views.concept", level="ERROR"),
        ):
            response = self.client_for("rdm_user").post(
                url, body, content_type="application/json"
            )
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(b"boom", response.content)

    def kibana_status(self, username):
        with mock.patch(
            "revproxy.views.ProxyView.dispatch", return_value=HttpResponse("ok")
        ) as upstream:
            response = self.client_for(username).get("/kibana/app/home")
        return response.status_code, upstream.called

    def test_anonymous_and_plain_users_cannot_use_kibana_proxy(self):
        for username in (None, "plain_user", "editor_user"):
            status, reached = self.kibana_status(username)
            self.assertIn(status, DENIED, username)
            self.assertFalse(reached, username)

    def test_kibana_proxy_group_setting_controls_access(self):
        with mock.patch.object(
            kibana.settings, "KIBANA_PROXY_GROUPS", ["Resource Editor"]
        ):
            self.assertEqual(self.kibana_status("editor_user"), (200, True))
            self.assertIn(self.kibana_status("plain_user")[0], DENIED)
        self.assertIn(self.kibana_status("editor_user")[0], DENIED)

    def test_superuser_can_use_kibana_proxy(self):
        User.objects.create_superuser("root_user", password=self.password)
        self.assertEqual(self.kibana_status("root_user"), (200, True))
