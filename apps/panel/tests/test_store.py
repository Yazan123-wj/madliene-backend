from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.orders.models import Order
from apps.panel.tests.base import PASSWORD, PanelTestCase
from apps.promotions.models import Banner, Promotion
from apps.shipping.models import ShippingMethod
from apps.users.models import Address, User

PROMOTIONS = "/api/v1/admin/promotions/"
METHODS = "/api/v1/admin/shipping-methods/"
CUSTOMERS = "/api/v1/admin/customers/"
BANNERS = "/api/v1/admin/banners/"


class PromotionTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def create(self, **overrides):
        body = {
            "name": "Opening week",
            "code": " open 10 ",
            "discount_type": "percent",
            "discount_value": "10.00",
        }
        body.update(overrides)
        return self.client.post(PROMOTIONS, body, format="json")

    def test_create_tidies_the_code(self):
        response = self.create()

        self.assertEqual(response.status_code, 201, response.content)
        promotion = response.json()["promotion"]
        self.assertEqual(promotion["code"], "OPEN10")
        self.assertEqual(promotion["state"], "live")
        self.assertEqual(promotion["times_used"], 0)
        self.assertEqual(promotion["minimum_subtotal"], "0.00")

    def test_invalid_discounts_are_refused(self):
        self.create()
        now = timezone.now()
        cases = {
            "code": {"code": "open10"},
            "discount_value": {"code": "BIG", "discount_value": "150"},
            "ends_at": {
                "code": "DATES",
                "starts_at": now.isoformat(),
                "ends_at": (now - timedelta(days=1)).isoformat(),
            },
            "discount_type": {"code": "TYPE", "discount_type": "bogus"},
            "minimum_subtotal": {"code": "MIN", "minimum_subtotal": "-1"},
            "name": {"code": "NAME", "name": ""},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self.create(**overrides)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(self.first_error(response)["field"], field)
        self.assertEqual(Promotion.objects.count(), 1)

    def test_a_zero_discount_is_refused(self):
        self.assertEqual(self.create(discount_value="0").status_code, 400)

    def test_a_fixed_discount_may_be_more_than_100(self):
        response = self.create(discount_type="fixed", discount_value="150.00")

        self.assertEqual(response.status_code, 201)

    def test_the_state_follows_dates_switch_and_use(self):
        now = timezone.now()
        promotion = self.create(usage_limit=2).json()["promotion"]
        url = f"{PROMOTIONS}{promotion['id']}/"

        def state(**changes):
            Promotion.objects.filter(pk=promotion["id"]).update(
                is_active=True, starts_at=None, ends_at=None, times_used=0
            )
            Promotion.objects.filter(pk=promotion["id"]).update(**changes)
            rows = self.client.get(PROMOTIONS).json()["promotions"]
            return rows[0]["state"]

        self.assertEqual(state(), "live")
        self.assertEqual(state(is_active=False), "off")
        self.assertEqual(state(starts_at=now + timedelta(days=1)), "scheduled")
        self.assertEqual(state(ends_at=now - timedelta(days=1)), "expired")
        self.assertEqual(state(times_used=2), "used_up")
        self.assertEqual(self.client.patch(url, {"is_active": False}, format="json").status_code, 200)

    def test_update_keeps_its_own_code_and_cannot_reset_the_use_count(self):
        promotion = self.create().json()["promotion"]
        Promotion.objects.update(times_used=4)

        response = self.client.patch(
            f"{PROMOTIONS}{promotion['id']}/",
            {"code": "open10", "name": "Renamed", "times_used": 0},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["promotion"]["name"], "Renamed")
        self.assertEqual(response.json()["promotion"]["times_used"], 4)

    def test_changing_only_the_type_rechecks_the_value(self):
        promotion = self.create(discount_type="fixed", discount_value="150.00").json()["promotion"]

        response = self.client.patch(
            f"{PROMOTIONS}{promotion['id']}/", {"discount_type": "percent"}, format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_delete(self):
        promotion = self.create().json()["promotion"]

        self.assertEqual(self.client.delete(f"{PROMOTIONS}{promotion['id']}/").status_code, 204)
        self.assertFalse(Promotion.objects.exists())


class ShippingMethodTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def create(self, **overrides):
        body = {"name": "Courier", "price": "5.00", "estimated_days_min": 1, "estimated_days_max": 2}
        body.update(overrides)
        return self.client.post(METHODS, body, format="json")

    def test_create_list_update_delete(self):
        created = self.create()
        self.assertEqual(created.status_code, 201, created.content)
        method = created.json()["method"]
        self.assertTrue(method["is_active"])

        listed = self.client.get(METHODS).json()["methods"]
        self.assertEqual([row["name"] for row in listed], ["Courier"])

        updated = self.client.patch(
            f"{METHODS}{method['id']}/", {"price": "0.00", "is_active": False}, format="json"
        )
        self.assertEqual(updated.json()["method"]["price"], "0.00")
        self.assertFalse(updated.json()["method"]["is_active"])

        self.assertEqual(self.client.delete(f"{METHODS}{method['id']}/").status_code, 204)
        self.assertFalse(ShippingMethod.objects.exists())

    def test_invalid_methods_are_refused(self):
        cases = {
            "price": {"price": "-1"},
            "estimated_days_max": {"estimated_days_min": 5, "estimated_days_max": 2},
            "name": {"name": " "},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self.create(**overrides)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.first_error(response)["field"], field)
        self.assertFalse(ShippingMethod.objects.exists())

    def test_changing_only_the_shortest_estimate_rechecks_the_range(self):
        method = self.create().json()["method"]

        response = self.client.patch(
            f"{METHODS}{method['id']}/", {"estimated_days_min": 9}, format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_deleting_a_method_keeps_orders_that_used_it(self):
        _product, variant = self.make_product()
        order = self.make_order(variant)
        method = ShippingMethod.objects.get()

        self.assertEqual(self.client.delete(f"{METHODS}{method.id}/").status_code, 204)

        detail = self.client.get(f"/api/v1/admin/orders/{order.id}/").json()["order"]
        self.assertEqual(detail["shipping_method_name"], "Courier")
        self.assertEqual(detail["shipment_status"], "pending")


class CustomerTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        self.buyer = User.objects.create_user(
            email="buyer@example.com", password=PASSWORD, first_name="Bea", last_name="Buyer"
        )

    def test_list_leaves_out_staff_and_never_exposes_passwords(self):
        response = self.client.get(CUSTOMERS)

        body = response.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual([row["email"] for row in body["customers"]], ["buyer@example.com"])
        self.assertEqual(body["customers"][0]["name"], "Bea Buyer")
        self.assertNotIn("password", response.content.decode())

    def test_totals_leave_out_cancelled_orders(self):
        _product, variant = self.make_product(stock=20)
        self.make_order(variant, quantity=1, user=self.buyer)
        self.make_order(variant, quantity=2, user=self.buyer)
        cancelled = self.make_order(variant, quantity=3, user=self.buyer)
        Order.objects.filter(pk=cancelled.id).update(status="cancelled")
        self.make_order(variant, quantity=1, email="guest@example.com")

        row = self.client.get(CUSTOMERS).json()["customers"][0]

        self.assertEqual(row["order_count"], 2)
        self.assertEqual(Decimal(row["total_spent"]), Decimal("53.00") + Decimal("101.00"))
        self.assertIsNotNone(row["last_order_at"])

    def test_a_customer_without_orders_has_zero_totals(self):
        row = self.client.get(CUSTOMERS).json()["customers"][0]

        self.assertEqual(row["order_count"], 0)
        self.assertEqual(row["total_spent"], "0.00")
        self.assertIsNone(row["last_order_at"])

    def test_detail_shows_addresses_and_orders(self):
        Address.objects.create(
            user=self.buyer,
            full_name="Bea Buyer",
            line1="1 Test Street",
            city="Testville",
            postal_code="00000",
            country="JO",
            is_default=True,
        )
        _product, variant = self.make_product()
        order = self.make_order(variant, user=self.buyer)

        customer = self.client.get(f"{CUSTOMERS}{self.buyer.id}/").json()["customer"]

        self.assertEqual(customer["addresses"][0]["city"], "Testville")
        self.assertEqual([row["number"] for row in customer["orders"]], [order.number])

    def test_staff_cannot_be_opened_as_customers(self):
        self.assertEqual(self.client.get(f"{CUSTOMERS}{self.staff.id}/").status_code, 404)

    def test_customers_are_read_only(self):
        url = f"{CUSTOMERS}{self.buyer.id}/"

        self.assertEqual(self.client.patch(url, {"is_staff": True}, format="json").status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.buyer.refresh_from_db()
        self.assertFalse(self.buyer.is_staff)


class BannerTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def create(self, **overrides):
        body = {"title": "Winter box", "link_url": "/shop"}
        body.update(overrides)
        return self.client.post(BANNERS, body, format="json")

    def test_new_banners_go_to_the_end(self):
        first = self.create(image=self.upload()).json()["banner"]
        second = self.create(title="Second").json()["banner"]

        self.assertEqual((first["position"], second["position"]), (0, 1))
        self.assertTrue(first["image"].startswith("/media/uploads/"))
        self.assertEqual(second["image"], "")

    def test_links_must_stay_on_the_site_or_be_full_addresses(self):
        for link in ["javascript:alert(1)", "//evil.example", "shop", "data:text/html,x"]:
            with self.subTest(link=link):
                response = self.create(link_url=link)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.first_error(response)["field"], "link_url")
        for link in ["", "/shop", "https://example.com/x"]:
            with self.subTest(link=link):
                self.assertEqual(self.create(link_url=link).status_code, 201)

    def test_update_and_remove_the_photo(self):
        banner = self.create(image=self.upload()).json()["banner"]

        response = self.client.patch(
            f"{BANNERS}{banner['id']}/",
            {"title": "Spring box", "image": "", "is_active": False},
            format="json",
        )

        updated = response.json()["banner"]
        self.assertEqual(updated["title"], "Spring box")
        self.assertEqual(updated["image"], "")
        self.assertFalse(updated["is_active"])
        self.assertEqual(updated["link_url"], "/shop")

    def test_reorder(self):
        ids = [self.create(title=title).json()["banner"]["id"] for title in ("A", "B", "C")]

        response = self.client.post(
            f"{BANNERS}order/", {"ids": [ids[2], ids[0], ids[1]]}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row["title"] for row in response.json()["banners"]], ["C", "A", "B"])
        self.assertEqual([row["position"] for row in response.json()["banners"]], [0, 1, 2])

    def test_reorder_with_a_stale_list_is_refused(self):
        ids = [self.create(title=title).json()["banner"]["id"] for title in ("A", "B")]

        for stale in ([ids[0]], [ids[0], ids[0]], [ids[0], ids[1], 999999]):
            with self.subTest(stale=stale):
                response = self.client.post(f"{BANNERS}order/", {"ids": stale}, format="json")
                self.assertEqual(response.status_code, 409)
        self.assertEqual(list(Banner.objects.values_list("id", flat=True)), ids)

    def test_delete(self):
        banner = self.create().json()["banner"]

        self.assertEqual(self.client.delete(f"{BANNERS}{banner['id']}/").status_code, 204)
        self.assertFalse(Banner.objects.exists())
