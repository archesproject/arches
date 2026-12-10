"""
ARCHES - a program developed to inventory and manage immovable cultural heritage.
Copyright (C) 2013 J. Paul Getty Trust and World Monuments Fund

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.
"""

import base64
import hashlib
import time
from unittest import mock

import pyotp

from django.http import HttpRequest
from django.urls import reverse
from django.contrib.auth import get_user
from django.contrib.auth.models import User, Group, AnonymousUser
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory
from django.test.client import Client
from django.test.utils import override_settings
from django.utils.http import urlencode
from oauth2_provider.models import AccessToken, Application

from arches.app.models.models import UserProfile
from arches.app.models.system_settings import settings
from arches.app.views.auth import LoginView, get_safe_redirect_url
from arches.app.views.concept import RDMView
from arches.app.utils.external_oauth_backend import ExternalOauthAuthenticationBackend
from arches.app.utils.arches_crypto import AESCipher
from arches.app.utils.betterJSONSerializer import JSONSerializer
from arches.app.utils.middleware import SetAnonymousUser
from arches.test.utils import sync_overridden_test_settings_to_arches
from tests.base_test import ArchesTestCase, OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET

# these tests can be run from the command line via
# python manage.py test tests.views.auth_tests --settings="tests.test_settings"


class AuthTests(ArchesTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.factory = RequestFactory()
        cls.client = Client()

        cls.user = User.objects.create_user(
            "test", "test@archesproject.org", "password"
        )

        rdm_admin_group = Group.objects.get(name="RDM Administrator")
        cls.user.groups.add(rdm_admin_group)
        cls.anonymous_user = User.objects.get(username="anonymous")

        cls.token = "abc"
        cls.oauth_client_id = OAUTH_CLIENT_ID
        cls.oauth_client_secret = OAUTH_CLIENT_SECRET

        AccessToken.objects.create(
            token=cls.token,
            expires="2068-01-01",
            scope="read write",
            application_id=44,
            user_id=cls.user.pk,
            token_checksum=hashlib.sha256(cls.token.encode("utf-8")).hexdigest(),
        )

    def tearDown(self):
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = False
        settings.FORCE_TWO_FACTOR_AUTHENTICATION = False

    def test_login(self):
        """
        Test that a user can login and is redirected to the home page

        """

        request = self.factory.post(
            reverse("auth"), {"username": "test", "password": "password"}
        )
        request.user = self.user
        apply_middleware(request)
        view = LoginView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location") == reverse("home"))

    def test_login_w_email(self):
        """
        Test that a user can login with their email address and is redirected to the home page

        """

        request = self.factory.post(
            reverse("auth"),
            {"username": "test@archesproject.org", "password": "password"},
        )
        request.user = self.user
        apply_middleware(request)
        view = LoginView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location") == reverse("home"))

    def test_invalid_credentials(self):
        """
        Test that a user can't login with invalid credentials

        """

        request = self.factory.post(
            reverse("auth"), {"username": "wrong", "password": "wrong"}
        )
        request.user = self.user
        apply_middleware(request)
        view = LoginView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 401)

    def test_logout(self):
        """
        Test that a user can logout

        """

        view = LoginView.as_view()

        request = self.factory.post(
            reverse("auth"), {"username": "test", "password": "password"}
        )
        request.user = self.user
        apply_middleware(request)
        response = view(request)

        request = self.factory.get(reverse("auth"), {"logout": "true"})
        request.user = self.user
        apply_middleware(request)
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location") == reverse("auth"))

    def test_next_urls_pointing_off_site_fall_back_to_the_landing_page(self):
        request = self.factory.get(reverse("auth"))
        off_site_next_urls = [
            "//evil.example",
            "https://evil.example",
            "/\\evil.example",
            "\\\\evil.example",
            "https:%2F%2Fevil.example",
            "/\t/evil.example",
            "///evil.example",
            "http:///evil.example",
            "javascript:alert(1)",
            "",
            None,
        ]
        for off_site_next_url in off_site_next_urls:
            with self.subTest(next_url=off_site_next_url):
                self.assertEqual(
                    get_safe_redirect_url(request, off_site_next_url),
                    settings.LOGIN_REDIRECT_URL,
                )

    def test_same_origin_next_urls_are_kept(self):
        request = self.factory.get(reverse("auth"))
        for same_origin_next_url in [
            "/search?query=1",
            "http://testserver/search",
            "/%2F%2Fevil.example",
        ]:
            with self.subTest(next_url=same_origin_next_url):
                self.assertEqual(
                    get_safe_redirect_url(request, same_origin_next_url),
                    same_origin_next_url,
                )

    def test_secure_requests_reject_insecure_next_urls(self):
        secure_request = self.factory.get(reverse("auth"), secure=True)
        self.assertEqual(
            get_safe_redirect_url(secure_request, "http://testserver/search"),
            settings.LOGIN_REDIRECT_URL,
        )
        self.assertEqual(
            get_safe_redirect_url(secure_request, "https://testserver/search"),
            "https://testserver/search",
        )

    def test_login_does_not_redirect_off_site(self):
        for next_url, expected_location in [
            ("https://evil.example", reverse("home")),
            ("/search", "/search"),
        ]:
            with self.subTest(next_url=next_url):
                request = self.factory.post(
                    reverse("auth"),
                    {"username": "test", "password": "password", "next": next_url},
                )
                request.user = self.user
                apply_middleware(request)
                response = LoginView.as_view()(request)

                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.get("location"), expected_location)

    def test_two_factor_login_does_not_redirect_off_site(self):
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = True

        with (
            mock.patch(
                "arches.app.models.models.UserProfile.encrypted_mfa_hash",
                new_callable=mock.PropertyMock,
                return_value="123456",
            ),
            mock.patch(
                "arches.app.utils.arches_crypto.AESCipher.decrypt",
                return_value=pyotp.random_base32(),
            ),
            mock.patch("pyotp.TOTP.verify", return_value=True),
        ):
            response = self.client.post(
                reverse("two-factor-authentication-login"),
                {
                    "username": "test",
                    "password": "password",
                    "user-has-enabled-two-factor-authentication": True,
                    "two-factor-authentication": "123456",
                    "next": "//evil.example",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.get("location"), reverse("home"))

    def test_external_oauth_start_does_not_keep_an_off_site_next_url(self):
        with (
            mock.patch.object(
                ExternalOauthAuthenticationBackend,
                "get_token_for_username",
                return_value=(None, None),
            ),
            mock.patch.object(
                ExternalOauthAuthenticationBackend,
                "get_authorization_url",
                return_value=("https://provider.example/authorize", "state"),
            ),
        ):
            self.client.get(
                reverse("external_oauth_start"),
                {"username": "test", "next": "https://evil.example"},
            )

        self.assertEqual(self.client.session["next"], settings.LOGIN_REDIRECT_URL)

    @mock.patch(
        "arches.app.models.models.UserProfile.encrypted_mfa_hash",
        new_callable=mock.PropertyMock,
    )
    def test_login_redirect_with_enable_two_factor_authentication_enabled(
        self, encrypted_mfa_hash
    ):
        """
        Tests that a user can login and is redirected to the two-factor authentication page if they have enabled two-factor authentication

        """
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = True

        encrypted_mfa_hash.return_value = "123456"

        response = self.client.post(
            reverse("auth"), {"username": "test", "password": "password"}
        )
        self.assertTemplateUsed(response, "two_factor_authentication_login.htm")

    def test_login_redirect_with_force_two_factor_authentication_enabled(self):
        """
        Tests that a user can login and is redirected to the two-factor authentication page
        if the administrator has forced two-factor authentication

        """
        settings.FORCE_TWO_FACTOR_AUTHENTICATION = True

        response = self.client.post(
            reverse("auth"), {"username": "test", "password": "password"}
        )
        self.assertTemplateUsed(response, "two_factor_authentication_login.htm")

    def test_user_cannot_pass_two_factor_authentication_with_incorrect_2fa_code(self):
        """
        Tests that a user cannot authenticate with an incorrect 2fa code

        """
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = True

        response = self.client.post(
            reverse("two-factor-authentication-login"),
            {
                "username": "test",
                "password": "password",
                "user-has-enabled-two-factor-authentication": True,
                "two-factor-authentication": 123456,
            },
        )

        self.assertTemplateUsed(response, "two_factor_authentication_login.htm")
        self.assertTrue(response.status_code == 401)

    def test_user_passes_two_factor_authentication_with_correct_2fa_code(self):
        """
        Tests that a user can authenticate with a correct 2fa code

        """
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = True

        with mock.patch(
            "arches.app.models.models.UserProfile.encrypted_mfa_hash",
            new_callable=mock.PropertyMock,
            return_value="123456",
        ):
            with mock.patch(
                "arches.app.utils.arches_crypto.AESCipher.decrypt",
                return_value=pyotp.random_base32(),
            ):
                with mock.patch("pyotp.TOTP.verify", return_value=True):
                    response = self.client.post(
                        reverse("two-factor-authentication-login"),
                        {
                            "username": "test",
                            "password": "password",
                            "user-has-enabled-two-factor-authentication": True,
                            "two-factor-authentication": "123456",
                        },
                    )

                    user = get_user(self.client)

                    self.assertTrue(user.is_authenticated)
                    self.assertTrue(response.status_code == 302)
                    self.assertTrue(response.get("location") == reverse("home"))

    def test_generate_new_2fa_secret_key_updates_UserProfile_encrypted_mfa_hash(self):
        """
        Tests that updating 2fa secret_key in the TwoFactorAuthentication settings view updates the mfa_hash of the UserProfile
        """
        settings.ENABLE_TWO_FACTOR_AUTHENTICATION = True

        user_profile = UserProfile.objects.get(user_id=self.user.pk)
        original_mfa_hash = user_profile.encrypted_mfa_hash

        link = (
            AESCipher(settings.SECRET_KEY)
            .encrypt(
                JSONSerializer().serialize({"ts": int(time.time()), "user": self.user})
            )
            .decode()
        )

        self.client.post(
            reverse("two-factor-authentication-settings"),
            {"link": link, "generate-qr-code-button": True},
        )

        user_profile = UserProfile.objects.get(
            user_id=self.user.pk
        )  # updated UserProfile
        updated_mfa_hash = user_profile.encrypted_mfa_hash

        self.assertNotEqual(original_mfa_hash, updated_mfa_hash)

    # TODO: improve this test
    def test_external_oauth(self):
        """
        Test that a user can login via an external oauth provider if the configuration is set in settings.py

        """
        settings.EXTERNAL_OAUTH_CONFIGURATION = {
            "client_id": "fake_client_id",
            "client_secret": "fake_client_secret",
            "uid_claim": "user",
            "authorization_endpoint": "https://fakeprovider.org/authorize",
            "token_endpoint": "https://fakeprovider.org/oauth/token",
            "user_info_endpoint": "https://fakeprovider.org/userinfo",
            "scopes": ["openid", "email", "profile", "offline_access"],
            "validate_id_token": True,
        }
        with (
            self.assertRaises(KeyError),
            self.assertLogs("arches.app.utils.external_oauth_backend", level="ERROR"),
        ):
            ExternalOauthAuthenticationBackend().authenticate(
                request=HttpRequest(), sso_authentication=True
            )

        ExternalOauthAuthenticationBackend().authenticate(
            request=HttpRequest(), sso_authentication=False
        )  # should not raise

    def test_get_oauth_token(self):
        key = "{0}:{1}".format(self.oauth_client_id, self.oauth_client_secret)
        client = Client(
            HTTP_AUTHORIZATION="Basic %s"
            % base64.b64encode(key.encode("UTF-8")).decode("UTF-8")
        )

        # make sure we can POST to the authorize endpoint and get back the proper form
        # response = client.post(reverse('auth'), {'username': 'test', 'password': 'password', 'next': 'oauth2:authorize'})
        # response = client.get(reverse('oauth2:authorize'), {
        #     'client_id': self.oauth_client_id,
        #     'state': 'random_state_string',
        #     'response_type': 'code'
        # }, follow=True)
        # form = response.context['form']
        # data = form.cleaned_data
        # self.assertTrue(response.status_code == 200)
        # self.assertTrue(data['client_id']  == self.oauth_client_id)

        # response = self.client.post(reverse('oauth2:token'), {
        #     'grant_type': 'password',
        #     'username': 'test',
        #     'password': 'password',
        #     'scope': 'read write',
        # })

        response = client.post(
            reverse("oauth2:token"),
            {
                "grant_type": "client_credentials",
                "scope": "read write",
                "client_id": self.oauth_client_id,
            },
        )

        # print response
        # {"access_token": "ZzVGlb8SLLeCOaogtyhRpBoFbKcuqI", "token_type": "Bearer", "expires_in": 36000, "scope": "read write"}
        self.assertTrue(response.status_code == 200)
        self.assertTrue(response.json()["token_type"] == "Bearer")

    def test_use_oauth_token_for_access_to_privileged_page(self):
        """
        Test that we can use a valid OAuth Token to gain access to a page that requires a logged in user

        """

        response = self.client.get(reverse("rdm", args=[""]))
        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location").split("?")[0] == reverse("auth"))
        self.assertTrue(
            response.get("location").split("?")[0] != reverse("rdm", args=[""])
        )

        response = self.client.get(
            reverse("rdm", args=[""]), HTTP_AUTHORIZATION="Bearer %s" % self.token
        )
        self.assertTrue(response.status_code == 200)

    def test_set_anonymous_user_middleware(self):
        """
        Test to check that any anonymous request to the system gets the anonymous user set on the
        request as opposed to the built-in AnonymousUser supplied by django

        """

        request = self.factory.get(reverse("home"))
        request.user = AnonymousUser()
        set_anonymous_user(request)

        self.assertTrue(request.user.username == "anonymous")
        self.assertTrue(request.user != AnonymousUser())

    def test_nonauth_user_access_to_RDM(self):
        """
        Test to check that a non-authenticated user can't access the RDM page, or POST data to the url

        """

        request = self.factory.get(reverse("rdm", args=[""]))
        request.user = AnonymousUser()
        apply_middleware(request)
        view = RDMView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location").split("?")[0] == reverse("auth"))

        # test get a concept
        request = self.factory.get(
            reverse("rdm", kwargs={"conceptid": "00000000-0000-0000-0000-000000000001"})
        )
        request.user = AnonymousUser()
        apply_middleware(request)
        view = RDMView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location").split("?")[0] == reverse("auth"))

        # test update a concept
        concept = {
            "id": "00000000-0000-0000-0000-000000000001",
            "legacyoid": "ARCHES",
            "nodetype": "ConceptScheme",
            "values": [],
            "subconcepts": [
                {
                    "values": [
                        {
                            "value": "test label",
                            "language": "en-US",
                            "category": "label",
                            "type": "prefLabel",
                            "id": "",
                            "conceptid": "",
                        },
                        {
                            "value": "",
                            "language": "en-US",
                            "category": "note",
                            "type": "scopeNote",
                            "id": "",
                            "conceptid": "",
                        },
                    ],
                    "relationshiptype": "hasTopConcept",
                    "nodetype": "Concept",
                    "id": "",
                    "legacyoid": "",
                    "subconcepts": [],
                    "parentconcepts": [],
                    "relatedconcepts": [],
                }
            ],
        }

        request = self.factory.post(
            reverse(
                "rdm", kwargs={"conceptid": "00000000-0000-0000-0000-000000000001"}
            ),
            concept,
        )
        request.user = AnonymousUser()
        apply_middleware(request)
        view = RDMView.as_view()
        response = view(request)

        self.assertTrue(response.status_code == 302)
        self.assertTrue(response.get("location").split("?")[0] == reverse("auth"))


def apply_middleware(request):
    save_session(request)
    set_anonymous_user(request)


def save_session(request):
    middleware = SessionMiddleware(request)
    middleware.process_request(request)
    request.session.save()


def set_anonymous_user(request):
    set_anon_middleware = SetAnonymousUser(request)
    set_anon_middleware.process_request(request)


def strip_response_location(response):
    return response.get("location").replace("http://testserver", "").split("?")[0]


# django-oauth-toolkit's endpoints only accept form-encoded bodies.
FORM_ENCODED = "application/x-www-form-urlencoded"


class DeviceSignInTests(ArchesTestCase):
    device_client_id = "device-sign-in-test-client"

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.add_users()
        Application.objects.create(
            name="Device sign-in test",
            client_id=cls.device_client_id,
            client_type=Application.CLIENT_PUBLIC,
            authorization_grant_type=Application.GRANT_DEVICE_CODE,
        )

    def test_device_code_page_requires_a_signed_in_user(self):
        response = self.client.get(reverse("oauth2:device"))
        self.assertRedirects(
            response,
            f"{reverse('auth')}?next={reverse('oauth2:device')}",
            fetch_redirect_response=False,
        )

    def test_device_client_id_is_not_found_when_device_sign_in_is_off(self):
        response = self.client.get(reverse("device_client_id"))
        self.assertEqual(response.status_code, 404)

    @override_settings(OAUTH_DEVICE_CLIENT_ID=device_client_id)
    def test_device_sign_in_issues_a_token_once_the_user_approves(self):
        with sync_overridden_test_settings_to_arches():
            client_id = self.client.get(reverse("device_client_id")).json()["clientid"]
        device_client = Client()
        authorization = device_client.post(
            reverse("oauth2:device-authorization"),
            urlencode({"client_id": client_id}),
            content_type=FORM_ENCODED,
        ).json()
        self.assertEqual(authorization["verification_uri"], "/o/device/")

        self.client.force_login(User.objects.get(username="ben"))
        confirm_response = self.client.post(
            authorization["verification_uri"],
            {"user_code": authorization["user_code"]},
        )
        self.client.post(confirm_response["Location"], {"action": "accept"})

        token_response = device_client.post(
            reverse("oauth2:token"),
            urlencode(
                {
                    "grant_type": Application.GRANT_DEVICE_CODE,
                    "device_code": authorization["device_code"],
                    "client_id": client_id,
                }
            ),
            content_type=FORM_ENCODED,
        )
        self.assertEqual(token_response.status_code, 200)
        access_token = AccessToken.objects.get(
            token=token_response.json()["access_token"]
        )
        self.assertEqual(access_token.user.username, "ben")

    @override_settings(OAUTH_DEVICE_CLIENT_ID=device_client_id)
    def test_device_token_request_rejects_unknown_and_pending_device_codes(self):
        device_client = Client()
        authorization = device_client.post(
            reverse("oauth2:device-authorization"),
            urlencode({"client_id": self.device_client_id}),
            content_type=FORM_ENCODED,
        ).json()
        self.assertNotIn("scope", authorization)

        def poll(device_code):
            return device_client.post(
                reverse("oauth2:token"),
                urlencode(
                    {
                        "grant_type": Application.GRANT_DEVICE_CODE,
                        "device_code": device_code,
                        "client_id": self.device_client_id,
                    }
                ),
                content_type=FORM_ENCODED,
            )

        pending = poll(authorization["device_code"])
        self.assertEqual(pending.status_code, 400)
        self.assertEqual(pending.json()["error"], "authorization_pending")
        self.assertEqual(poll("not-a-device-code").status_code, 404)
        self.assertFalse(AccessToken.objects.exists())
