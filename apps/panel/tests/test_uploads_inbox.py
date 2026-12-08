import io
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.inquiries.models import Inquiry
from apps.panel.authentication import issue_upload_ticket
from apps.panel.tests.base import PASSWORD, PanelTestCase, photo
from apps.users.models import User

UPLOADS = "/api/v1/admin/uploads/"
TICKET = "/api/v1/admin/uploads/ticket/"
INQUIRIES = "/api/v1/admin/inquiries/"
PUBLIC_INQUIRIES = "/api/v1/inquiries/"


class UploadTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def post(self, upload, client=None):
        return (client or self.client).post(UPLOADS, {"file": upload}, format="multipart")

    def test_a_photo_is_stored_under_a_new_name_and_served_back(self):
        url = self.upload(name="../../evil name.png")

        self.assertRegex(url, r"^/media/uploads/\d{4}/\d{2}/[0-9a-f]{32}\.png$")
        stored = Path(settings.MEDIA_ROOT) / url.removeprefix("/media/")
        self.assertTrue(stored.is_file())
        served = APIClient().get(url)
        self.assertEqual(served.status_code, 200)
        self.assertEqual(served["Content-Type"], "image/png")

    def test_the_extension_comes_from_the_file_not_its_name(self):
        url = self.upload(name="cake.png", image_format="JPEG")

        self.assertTrue(url.endswith(".jpg"))

    def test_files_that_are_not_photos_are_refused(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        cases = {
            "html": SimpleUploadedFile("cake.png", b"<html><script>alert(1)</script></html>"),
            "svg": SimpleUploadedFile("cake.svg", svg, content_type="image/svg+xml"),
            "empty": SimpleUploadedFile("cake.png", b""),
            "gif": photo(name="cake.gif", image_format="GIF"),
        }
        before = set(Path(settings.MEDIA_ROOT).rglob("*.*"))
        for label, upload in cases.items():
            with self.subTest(label=label):
                response = self.post(upload)
                self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*.*")), before)

    def test_a_request_without_a_file_is_refused(self):
        response = self.client.post(UPLOADS, {}, format="multipart")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.first_error(response)["field"], "file")

    def test_oversized_files_and_huge_photos_are_refused(self):
        with mock.patch("apps.panel.media.MAX_UPLOAD_BYTES", 10):
            too_heavy = self.post(photo())
        with mock.patch("apps.panel.media.MAX_IMAGE_SIDE", 20):
            too_wide = self.post(photo())

        self.assertEqual(self.first_error(too_heavy)["code"], "too_large")
        self.assertEqual(self.first_error(too_wide)["code"], "too_large")

    def test_visitors_and_customers_cannot_upload(self):
        self.assertEqual(self.post(photo(), client=self.panel_client()).status_code, 401)

    def test_a_ticket_uploads_without_the_cookie(self):
        ticket = self.client.post(TICKET).json()
        self.assertIsNone(ticket["url"])
        direct = APIClient()
        direct.credentials(HTTP_AUTHORIZATION=f"Bearer {ticket['token']}")

        response = self.post(photo(), client=direct)

        self.assertEqual(response.status_code, 201, response.content)

    @override_settings(PUBLIC_API_ORIGIN="https://api.example.com/")
    def test_the_ticket_points_at_the_public_api_when_one_is_set(self):
        ticket = self.client.post(TICKET).json()

        self.assertEqual(ticket["url"], "https://api.example.com/api/v1/admin/uploads/")

    def test_forged_expired_and_revoked_tickets_are_refused(self):
        customer = User.objects.create_user(email="buyer@example.com", password=PASSWORD)
        cases = {
            "forged": "1:made-up",
            "customer": issue_upload_ticket(customer),
        }
        for label, token in cases.items():
            with self.subTest(label=label):
                direct = APIClient()
                direct.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                self.assertEqual(self.post(photo(), client=direct).status_code, 401)

        token = issue_upload_ticket(self.staff)
        direct = APIClient()
        direct.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        with mock.patch("apps.panel.authentication.UPLOAD_TICKET_LIFETIME", -1):
            self.assertEqual(self.post(photo(), client=direct).status_code, 401)
        self.staff.is_staff = False
        self.staff.save()
        self.assertEqual(self.post(photo(), client=direct).status_code, 401)

    def test_a_ticket_only_opens_uploads(self):
        token = self.client.post(TICKET).json()["token"]
        direct = APIClient()
        direct.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_PANEL_REQUEST="1")

        self.assertEqual(direct.get("/api/v1/admin/products/").status_code, 401)
        self.assertEqual(direct.get("/api/v1/admin/auth/me/").status_code, 401)

    def test_media_cannot_be_used_to_read_other_files(self):
        for path in ["/media/../manage.py", "/media/%2e%2e/manage.py", "/media/..%2fmanage.py"]:
            with self.subTest(path=path):
                response = APIClient().get(path)
                self.assertIn(response.status_code, (400, 404))
                self.assertNotIn(b"DJANGO_SETTINGS_MODULE", b"".join(response))


class InquiryInboxTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def send(self, client=None, **overrides):
        body = {
            "kind": "event",
            "full_name": "Dana Guest",
            "email": "Dana@Example.com",
            "message": "A cake for sixty.",
            "details": {"Date": "12 March", "Guests": " 60 ", "Venue": ""},
        }
        body.update(overrides)
        return (client or APIClient()).post(PUBLIC_INQUIRIES, body, format="json")

    def test_a_visitor_can_send_an_inquiry_without_an_account(self):
        response = self.send()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["received"], True)
        inquiry = Inquiry.objects.get()
        self.assertEqual(inquiry.email, "dana@example.com")
        self.assertEqual(inquiry.status, "new")
        self.assertEqual(inquiry.details, {"Date": "12 March", "Guests": "60"})

    def test_a_visitor_cannot_choose_the_status_or_read_the_inbox(self):
        self.send(status="closed")

        self.assertEqual(Inquiry.objects.get().status, "new")
        self.assertEqual(APIClient().get(PUBLIC_INQUIRIES).status_code, 405)
        self.assertEqual(APIClient().get(INQUIRIES).status_code, 401)

    def test_invalid_inquiries_are_refused(self):
        cases = {
            "kind": {"kind": "prank"},
            "email": {"email": "not-an-email"},
            "message": {"message": "x" * 4001},
            "full_name": {"full_name": ""},
            "details": {"details": {f"q{i}": "a" for i in range(13)}},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self.send(**overrides)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.first_error(response)["field"], field)
        for details in ({"q": {"nested": "x"}}, {"q": "x" * 501}, ["list"]):
            with self.subTest(details=details):
                self.assertEqual(self.send(details=details).status_code, 400)
        self.assertFalse(Inquiry.objects.exists())

    def test_the_form_is_limited_per_address(self):
        statuses = [self.send().status_code for _attempt in range(11)]

        self.assertEqual(statuses[:10], [201] * 10)
        self.assertEqual(statuses[10], 429)

    def test_staff_see_the_inbox_newest_first_and_can_move_an_inquiry_along(self):
        self.send(full_name="First")
        self.send(full_name="Second", kind="franchise")

        body = self.client.get(INQUIRIES).json()

        self.assertEqual(body["total"], 2)
        self.assertEqual([row["full_name"] for row in body["inquiries"]], ["Second", "First"])
        self.assertEqual(body["inquiries"][1]["details"], {"Date": "12 March", "Guests": "60"})

        inquiry_id = body["inquiries"][0]["id"]
        moved = self.client.patch(
            f"{INQUIRIES}{inquiry_id}/", {"status": "in_review"}, format="json"
        )
        self.assertEqual(moved.json()["inquiry"]["status"], "in_review")
        refused = self.client.patch(f"{INQUIRIES}{inquiry_id}/", {"status": "lost"}, format="json")
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(Inquiry.objects.get(pk=inquiry_id).status, "in_review")

    def test_staff_cannot_rewrite_what_a_visitor_sent(self):
        self.send()
        inquiry = Inquiry.objects.get()

        self.client.patch(
            f"{INQUIRIES}{inquiry.id}/",
            {"status": "closed", "message": "Rewritten", "email": "x@example.com"},
            format="json",
        )

        inquiry.refresh_from_db()
        self.assertEqual(inquiry.status, "closed")
        self.assertEqual(inquiry.message, "A cake for sixty.")
        self.assertEqual(inquiry.email, "dana@example.com")


class EnsureAdminTests(PanelTestCase):
    def run_command(self, **env):
        from django.core.management import call_command

        out = io.StringIO()
        with mock.patch.dict("os.environ", env, clear=False):
            call_command("ensure_admin", stdout=out)
        return out.getvalue()

    def test_it_does_nothing_without_both_values(self):
        with mock.patch.dict("os.environ", clear=False) as environ:
            environ.pop("PANEL_ADMIN_EMAIL", None)
            environ.pop("PANEL_ADMIN_PASSWORD", None)
            self.run_command()

        self.assertEqual(User.objects.count(), 1)

    def test_it_creates_a_staff_account_that_can_sign_in(self):
        self.run_command(PANEL_ADMIN_EMAIL="Owner@Example.com", PANEL_ADMIN_PASSWORD=PASSWORD)

        owner = User.objects.get(email="owner@example.com")
        self.assertTrue(owner.is_staff and owner.is_superuser)
        self.assertEqual(self.sign_in(email="owner@example.com").status_code, 200)

    def test_it_never_changes_an_existing_account(self):
        User.objects.create_user(email="buyer@example.com", password=PASSWORD)

        self.run_command(PANEL_ADMIN_EMAIL="buyer@example.com", PANEL_ADMIN_PASSWORD="Another-Pass-99")

        buyer = User.objects.get(email="buyer@example.com")
        self.assertFalse(buyer.is_staff)
        self.assertTrue(buyer.check_password(PASSWORD))

    def test_it_refuses_a_weak_password(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            self.run_command(PANEL_ADMIN_EMAIL="owner@example.com", PANEL_ADMIN_PASSWORD="12345")
        self.assertFalse(User.objects.filter(email="owner@example.com").exists())
