from django.contrib.auth.models import AnonymousUser, User
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory, override_settings
from django.template import Context, Template
from django.urls import reverse

from arches.templatetags.template_tags import default_admin_password_banner
from tests.base_test import ArchesTestCase

# these tests can be run from the command line via
# python manage.py test tests.utils.test_default_admin_password --settings="tests.test_settings"


class DefaultAdminPasswordTests(ArchesTestCase):
    def make_request(self, user):
        request = RequestFactory().get("/")
        request.user = user
        request.session = SessionStore()
        return request

    def flag(self, user):
        context = {"request": self.make_request(user)}
        return default_admin_password_banner(context)["show"]

    @override_settings(DEBUG=False)
    def test_true_for_admin_with_default_password(self):
        admin = User.objects.get(username="admin")
        admin.set_password("admin")
        admin.save()
        self.assertTrue(self.flag(admin))

    @override_settings(DEBUG=True)
    def test_false_when_debug(self):
        self.assertFalse(self.flag(User.objects.get(username="admin")))

    @override_settings(DEBUG=False)
    def test_false_after_password_change_in_same_session(self):
        admin = User.objects.get(username="admin")
        admin.set_password("admin")
        admin.save()
        context = {"request": self.make_request(admin)}
        self.assertTrue(default_admin_password_banner(context)["show"])

        admin.set_password("a-strong-new-password")
        admin.save()
        context["request"].user = User.objects.get(username="admin")
        self.assertFalse(default_admin_password_banner(context)["show"])

    @override_settings(DEBUG=False)
    def test_false_for_other_user_with_admin_password(self):
        user = User.objects.create_user("notadmin", password="admin")
        self.assertFalse(self.flag(user))

    @override_settings(DEBUG=False)
    def test_false_for_anonymous(self):
        self.assertFalse(self.flag(AnonymousUser()))
        self.assertFalse(self.flag(User.objects.get(username="anonymous")))

    def render_banner(self, user):
        return Template(
            "{% load template_tags %}{% default_admin_password_banner %}"
        ).render(Context({"request": self.make_request(user)}))

    def test_banner_rendered_only_when_not_debug(self):
        admin = User.objects.get(username="admin")
        admin.set_password("admin")
        admin.save()
        profile_url = reverse("user_profile_manager")

        with override_settings(DEBUG=False):
            html = self.render_banner(admin)
            self.assertIn("default password", html)
            self.assertIn(f'<a href="{profile_url}"', html)

        with override_settings(DEBUG=True):
            self.assertNotIn("default password", self.render_banner(admin))
