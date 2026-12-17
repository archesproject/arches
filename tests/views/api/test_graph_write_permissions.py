from django.contrib.auth.models import AnonymousUser, Group, User
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from django.urls import reverse

from arches.app.models.graph import Graph
from arches.app.models.models import GraphModel

from arches.app.views.api.graph import GraphHasUnpublishedChanges

from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.views.api.test_graph_write_permissions --settings="tests.test_settings"


class GraphWriteGuardsTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.graph = Graph.objects.create_graph(name="GRAPH_WRITE_GUARDS_TEST")
        Graph.objects.filter(source_identifier_id=cls.graph.pk).delete()
        GraphModel.objects.filter(pk=cls.graph.pk).update(is_active=True)
        cls.editor = User.objects.create(username="graph_editor")
        cls.editor.groups.add(Group.objects.get(name="Graph Editor"))
        cls.superuser = User.objects.create_superuser("root", "root@example.com", "x")
        cls.plain_user = User.objects.create(username="plain_user")

    def setUp(self):
        self.active_url = reverse("graph_is_active_api", args=[self.graph.pk])
        self.draft_url = reverse("draft_graph_api", args=[self.graph.pk])

    def is_active(self):
        return GraphModel.objects.get(pk=self.graph.pk).is_active

    def draft_exists(self):
        return Graph.objects.filter(source_identifier_id=self.graph.pk).exists()

    def create_draft(self):
        self.graph.create_draft_graph()

    def assert_denied_for(self, login_user):
        if login_user:
            self.client.force_login(login_user)

        response = self.client.post(self.active_url, {"is_active": "false"})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.is_active())

        response = self.client.post(self.draft_url)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.draft_exists())

        self.create_draft()
        response = self.client.get(self.draft_url)
        self.assertEqual(response.status_code, 403)

        response = self.client.delete(self.draft_url)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.draft_exists())

    def test_anonymous_cannot_write(self):
        self.assert_denied_for(None)

    def test_user_without_graph_editor_group_cannot_write(self):
        self.assert_denied_for(self.plain_user)

    def test_reads_unchanged_for_anonymous(self):
        self.assertEqual(self.client.get(self.active_url).status_code, 200)

    def assert_allowed_for(self, user):
        self.client.force_login(user)

        response = self.client.post(self.active_url, {"is_active": "false"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.is_active())

        response = self.client.post(self.draft_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.draft_exists())

        response = self.client.get(self.draft_url)
        self.assertEqual(response.status_code, 200)

        response = self.client.delete(self.draft_url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.draft_exists())

    def test_graph_editor_can_write(self):
        self.assert_allowed_for(self.editor)

    def test_superuser_can_write(self):
        self.assert_allowed_for(self.superuser)

    # This view has no URL route in this release, so it is called directly.
    def post_unpublished_changes(self, user):
        request = RequestFactory().post("/", {"has_unpublished_changes": "true"})
        request.user = user
        return GraphHasUnpublishedChanges.as_view()(request, graph_id=self.graph.pk)

    def has_unpublished_changes(self):
        return GraphModel.objects.get(pk=self.graph.pk).has_unpublished_changes

    def test_unpublished_changes_denied_without_graph_editor_group(self):
        for user in (AnonymousUser(), self.plain_user):
            with self.subTest(user=user):
                with self.assertRaises(PermissionDenied):
                    self.post_unpublished_changes(user)
                self.assertFalse(self.has_unpublished_changes())

    def test_unpublished_changes_allowed_for_editor_and_superuser(self):
        for user in (self.editor, self.superuser):
            with self.subTest(user=user):
                GraphModel.objects.filter(pk=self.graph.pk).update(
                    has_unpublished_changes=False
                )
                self.assertEqual(self.post_unpublished_changes(user).status_code, 200)
                self.assertTrue(self.has_unpublished_changes())
