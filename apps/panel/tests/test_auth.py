from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.panel.models import PanelSession
from apps.panel.sessions import ABSOLUTE_LIFETIME, COOKIE_NAME
from apps.panel.tests.base import PASSWORD, PanelTestCase
from apps.users.models import User

ME = "/api/v1/admin/auth/me/"
LOGIN = "/api/v1/admin/auth/login/"

PROTECTED_GETS = [
    ME,
    "/api/v1/admin/overview/",
    "/api/v1/admin/categories/",
    "/api/v1/admin/products/",
    "/api/v1/admin/inventory/",
    "/api/v1/admin/orders/",
    "/api/v1/admin/promotions/",
    "/api/v1/admin/shipping-methods/",
    "/api/v1/admin/customers/",
    "/api/v1/admin/banners/",
    "/api/v1/admin/inquiries/",
]


class SignInTests(PanelTestCase):
    def test_staff_signs_in_and_gets_an_httponly_cookie(self):
        response = self.sign_in()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["user"],
            {
                "id": self.staff.id,
                "email": "staff@example.com",
                "name": "Sam Staff",
                "role": "ADMIN",
            },
        )
        self.assertEqual(response.json()["store"], {"currency": settings.DEFAULT_CURRENCY})
        cookie = response.cookies[COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(self.client.get(ME).status_code, 200)

    def test_the_cookie_value_is_not_stored_in_the_database(self):
        response = self.sign_in()

        raw_key = response.cookies[COOKIE_NAME].value
        session = PanelSession.objects.get()
        self.assertNotEqual(session.key_hash, raw_key)
        self.assertEqual(len(session.key_hash), 64)

    def test_email_is_matched_without_regard_to_case(self):
        response = self.sign_in(email="  Staff@Example.COM ")

        self.assertEqual(response.status_code, 200)

    def test_wrong_password_is_refused(self):
        response = self.sign_in(password="not-the-password")

        self.assertEqual(response.status_code, 401)
        self.assertNotIn(COOKIE_NAME, response.cookies)

    def test_customers_cannot_sign_in_and_get_the_same_answer_as_a_wrong_password(self):
        User.objects.create_user(email="buyer@example.com", password=PASSWORD)

        customer = self.sign_in(email="buyer@example.com")
        wrong = self.sign_in(password="not-the-password")

        self.assertEqual(customer.status_code, 401)
        self.assertEqual(self.first_error(customer)["detail"], self.first_error(wrong)["detail"])
        self.assertFalse(PanelSession.objects.exists())

    def test_deactivated_staff_cannot_sign_in(self):
        self.staff.is_active = False
        self.staff.save()

        self.assertEqual(self.sign_in().status_code, 401)

    def test_sign_in_needs_the_panel_header(self):
        response = APIClient().post(
            LOGIN, {"email": "staff@example.com", "password": PASSWORD}, format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(PanelSession.objects.exists())

    def test_five_wrong_passwords_lock_the_email_even_for_the_right_one(self):
        for _attempt in range(5):
            self.assertEqual(self.sign_in(password="wrong").status_code, 401)

        locked = self.sign_in()

        self.assertEqual(locked.status_code, 429)
        self.assertFalse(PanelSession.objects.exists())

    def test_a_successful_sign_in_clears_earlier_failures(self):
        for _attempt in range(4):
            self.sign_in(password="wrong")
        self.assertEqual(self.sign_in().status_code, 200)

        for _attempt in range(4):
            self.sign_in(password="wrong")

        self.assertEqual(self.sign_in().status_code, 200)


class SessionTests(PanelTestCase):
    def test_every_panel_endpoint_refuses_visitors_who_are_not_signed_in(self):
        for path in PROTECTED_GETS:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_a_storefront_token_does_not_open_the_panel(self):
        token = Token.objects.create(user=self.staff)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}", HTTP_X_PANEL_REQUEST="1")

        self.assertEqual(client.get("/api/v1/admin/products/").status_code, 401)

    def test_changes_without_the_panel_header_are_refused(self):
        self.sign_in()
        bare = APIClient()
        bare.cookies[COOKIE_NAME] = self.client.cookies[COOKIE_NAME].value

        self.assertEqual(bare.get(ME).status_code, 200)
        response = bare.post("/api/v1/admin/categories/", {"name": "Cakes"}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_sign_out_ends_the_session_on_the_server(self):
        self.sign_in()
        raw_key = self.client.cookies[COOKIE_NAME].value

        response = self.client.post("/api/v1/admin/auth/logout/")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies[COOKIE_NAME].value, "")
        self.assertFalse(PanelSession.objects.exists())
        replay = self.panel_client()
        replay.cookies[COOKIE_NAME] = raw_key
        self.assertEqual(replay.get(ME).status_code, 401)

    def test_an_expired_session_is_refused(self):
        self.sign_in()
        PanelSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/admin/auth/refresh/").status_code, 401)

    def test_refresh_pushes_the_expiry_forward(self):
        self.sign_in()
        soon = timezone.now() + timedelta(minutes=5)
        PanelSession.objects.update(expires_at=soon)

        response = self.client.post("/api/v1/admin/auth/refresh/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], "staff@example.com")
        self.assertGreater(PanelSession.objects.get().expires_at, soon + timedelta(hours=1))

    def test_refresh_never_extends_past_the_absolute_limit(self):
        self.sign_in()
        started = timezone.now() - ABSOLUTE_LIFETIME + timedelta(minutes=10)
        PanelSession.objects.update(
            created_at=started, expires_at=timezone.now() + timedelta(minutes=5)
        )

        self.client.post("/api/v1/admin/auth/refresh/")

        self.assertEqual(PanelSession.objects.get().expires_at, started + ABSOLUTE_LIFETIME)

    def test_losing_staff_access_ends_an_open_session(self):
        self.sign_in()
        self.staff.is_staff = False
        self.staff.save()

        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertFalse(PanelSession.objects.exists())

    def test_signing_in_clears_out_expired_sessions(self):
        PanelSession.objects.create(
            user=self.staff, key_hash="a" * 64, expires_at=timezone.now() - timedelta(days=1)
        )

        self.sign_in()

        self.assertEqual(PanelSession.objects.count(), 1)
        self.assertNotEqual(PanelSession.objects.get().key_hash, "a" * 64)
