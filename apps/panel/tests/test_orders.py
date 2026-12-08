from apps.inventory.models import InventoryItem
from apps.orders.models import Order
from apps.panel.tests.base import PanelTestCase
from apps.payments.models import Payment
from apps.shipping.models import Shipment

ORDERS = "/api/v1/admin/orders/"


class OrderTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        self.product, self.variant = self.make_product(stock=10)
        self.order = self.make_order(self.variant, quantity=2)
        self.url = f"{ORDERS}{self.order.id}/"

    def stock(self):
        item = InventoryItem.objects.get(variant=self.variant)
        return item.quantity, item.reserved

    def move(self, status, **extra):
        return self.client.patch(self.url, {"status": status, **extra}, format="json")

    def test_list_summarises_each_order(self):
        response = self.client.get(ORDERS)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        row = body["orders"][0]
        self.assertEqual(row["number"], self.order.number)
        self.assertEqual(row["email"], "buyer@example.com")
        self.assertEqual(row["customer_name"], "Test Customer")
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["item_count"], 2)
        self.assertEqual(row["total"], "101.00")
        self.assertEqual(row["payment_status"], "pending")
        self.assertEqual(row["shipment_status"], "pending")

    def test_detail_lists_the_lines_and_the_moves_that_are_allowed(self):
        order = self.client.get(self.url).json()["order"]

        self.assertEqual(order["subtotal"], "96.00")
        self.assertEqual(order["shipping_total"], "5.00")
        self.assertEqual(order["shipping_method_name"], "Courier")
        self.assertEqual(order["shipping_address"]["city"], "Testville")
        self.assertEqual(len(order["items"]), 1)
        self.assertEqual(order["items"][0]["product_name"], "Honey cake")
        self.assertEqual(order["items"][0]["line_total"], "96.00")
        self.assertEqual(order["next_statuses"], ["paid", "processing", "cancelled"])

    def test_placing_an_order_holds_stock_without_removing_it(self):
        self.assertEqual(self.stock(), (10, 2))

    def test_marking_paid_captures_the_payment_and_keeps_the_stock_held(self):
        response = self.move("paid")

        self.assertEqual(response.status_code, 200, response.content)
        order = response.json()["order"]
        self.assertEqual(order["status"], "paid")
        self.assertEqual(order["payment_status"], "captured")
        self.assertEqual(self.stock(), (10, 2))

    def test_shipping_takes_the_stock_off_the_shelf_and_records_tracking(self):
        self.move("processing")

        response = self.move("shipped", tracking_number="  TRK-123 ")

        order = response.json()["order"]
        self.assertEqual(order["status"], "shipped")
        self.assertEqual(order["shipment_status"], "shipped")
        self.assertEqual(order["tracking_number"], "TRK-123")
        self.assertIsNotNone(order["shipped_at"])
        self.assertEqual(order["next_statuses"], ["delivered"])
        self.assertEqual(self.stock(), (8, 0))

    def test_delivering_does_not_touch_stock_again(self):
        self.move("paid")
        self.move("shipped")

        response = self.move("delivered")

        order = response.json()["order"]
        self.assertEqual(order["status"], "delivered")
        self.assertEqual(order["shipment_status"], "delivered")
        self.assertEqual(order["next_statuses"], [])
        self.assertEqual(self.stock(), (8, 0))

    def test_cancelling_releases_the_held_stock(self):
        response = self.move("cancelled")

        self.assertEqual(response.json()["order"]["status"], "cancelled")
        self.assertEqual(self.stock(), (10, 0))
        self.assertEqual(Payment.objects.get(order=self.order).status, "pending")

    def test_moves_that_skip_or_reverse_the_flow_are_refused(self):
        refused = [
            ("pending", "shipped"),
            ("pending", "delivered"),
            ("shipped", "cancelled"),
            ("shipped", "pending"),
            ("delivered", "shipped"),
            ("cancelled", "pending"),
            ("cancelled", "paid"),
        ]
        for current, target in refused:
            with self.subTest(current=current, target=target):
                Order.objects.filter(pk=self.order.id).update(status=current)
                before = self.stock()

                response = self.move(target)

                self.assertEqual(response.status_code, 409, response.content)
                self.assertEqual(self.first_error(response)["code"], "invalid_transition")
                self.assertEqual(Order.objects.get(pk=self.order.id).status, current)
                self.assertEqual(self.stock(), before)

    def test_an_unknown_status_or_an_empty_change_is_refused(self):
        self.assertEqual(self.move("teleported").status_code, 400)
        self.assertEqual(self.client.patch(self.url, {}, format="json").status_code, 400)

    def test_tracking_can_be_corrected_after_shipping(self):
        self.move("paid")
        self.move("shipped", tracking_number="TRK-1")

        response = self.client.patch(self.url, {"tracking_number": "TRK-2"}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["order"]["tracking_number"], "TRK-2")
        self.assertEqual(response.json()["order"]["status"], "shipped")
        self.assertEqual(self.stock(), (8, 0))

    def test_an_order_keeps_its_lines_after_the_product_is_deleted(self):
        self.move("cancelled")
        self.client.delete(f"/api/v1/admin/products/{self.product.id}/")

        order = self.client.get(self.url).json()["order"]

        self.assertEqual(order["items"][0]["product_name"], "Honey cake")
        self.assertEqual(order["items"][0]["variant_name"], "Small")

    def test_shipping_an_order_whose_product_was_deleted_still_works(self):
        self.variant.delete()

        response = self.move("paid")
        shipped = self.move("shipped")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(shipped.status_code, 200)
        self.assertEqual(Shipment.objects.get(order=self.order).status, "shipped")

    def test_a_missing_order_is_not_found(self):
        self.assertEqual(self.client.get(f"{ORDERS}999999/").status_code, 404)
        self.assertEqual(
            self.client.patch(f"{ORDERS}999999/", {"status": "paid"}, format="json").status_code,
            404,
        )


class OverviewTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def test_an_empty_store_reports_zeroes(self):
        body = self.client.get("/api/v1/admin/overview/").json()

        self.assertEqual(
            body["stats"],
            {
                "openOrders": 0,
                "liveProducts": 0,
                "hiddenProducts": 0,
                "lowStock": 0,
                "openInquiries": 0,
                "openEventInquiries": 0,
                "openBusinessInquiries": 0,
                "openFranchiseInquiries": 0,
            },
        )
        self.assertEqual(body["low_stock"], [])
        self.assertEqual(body["hidden_products"], [])
        self.assertEqual(body["recent_orders"], [])

    def test_counts_follow_orders_products_stock_and_inquiries(self):
        from apps.inquiries.models import Inquiry

        category = self.make_category()
        _plenty, plenty_variant = self.make_product("Honey cake", category=category, stock=20)
        self.make_product("Almost gone", category=category, stock=2)
        hidden, _variant = self.make_product("Hidden cake", category=category, stock=0)
        hidden.is_active = False
        hidden.save()
        open_order = self.make_order(plenty_variant, quantity=1)
        done = self.make_order(plenty_variant, quantity=1)
        Order.objects.filter(pk=done.id).update(status="delivered")
        for kind, status in (
            ("event", "new"),
            ("event", "in_review"),
            ("event", "closed"),
            ("franchise", "new"),
            ("business", "closed"),
        ):
            Inquiry.objects.create(
                kind=kind, full_name="A", email="a@example.com", message="Hi", status=status
            )

        body = self.client.get("/api/v1/admin/overview/").json()

        self.assertEqual(
            body["stats"],
            {
                "openOrders": 1,
                "liveProducts": 2,
                "hiddenProducts": 1,
                "lowStock": 1,
                "openInquiries": 3,
                "openEventInquiries": 2,
                "openBusinessInquiries": 0,
                "openFranchiseInquiries": 1,
            },
        )
        self.assertEqual([row["product_name"] for row in body["low_stock"]], ["Almost gone"])
        self.assertEqual(body["low_stock"][0]["available"], 2)
        self.assertEqual([row["name"] for row in body["hidden_products"]], ["Hidden cake"])
        self.assertEqual([row["number"] for row in body["recent_orders"]], [open_order.number])
