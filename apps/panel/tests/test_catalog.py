from apps.categories.models import Category
from apps.inventory.models import InventoryItem
from apps.panel.tests.base import PanelTestCase
from apps.products.models import Product, ProductVariant

CATEGORIES = "/api/v1/admin/categories/"
PRODUCTS = "/api/v1/admin/products/"
INVENTORY = "/api/v1/admin/inventory/"


class CategoryTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def create(self, **overrides):
        body = {"name": "Cakes", "children": [{"name": "Layer"}, {"name": "Cheesecake"}]}
        body.update(overrides)
        return self.client.post(CATEGORIES, body, format="json")

    def test_create_with_types_and_a_photo(self):
        image = self.upload()

        response = self.create(image=image, description="Whole cakes.")

        self.assertEqual(response.status_code, 201, response.content)
        category = response.json()["category"]
        self.assertEqual(category["name"], "Cakes")
        self.assertEqual(category["slug"], "cakes")
        self.assertEqual(category["image"], image)
        self.assertEqual([child["name"] for child in category["children"]], ["Cheesecake", "Layer"])
        self.assertEqual(Category.objects.filter(parent_id=category["id"]).count(), 2)

    def test_list_shows_only_top_level_categories_with_product_counts(self):
        cakes = self.make_category("Cakes")
        layer = self.make_category("Layer", parent=cakes)
        self.make_product("Honey cake", category=layer)
        self.make_product("Plain cake", category=cakes)

        categories = self.client.get(CATEGORIES).json()["categories"]

        self.assertEqual([category["name"] for category in categories], ["Cakes"])
        self.assertEqual(categories[0]["product_count"], 1)
        self.assertEqual(categories[0]["children"][0]["product_count"], 1)

    def test_a_second_category_with_the_same_name_is_refused(self):
        self.create()

        response = self.create(name="cakes", children=[])

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.first_error(response)["field"], "name")

    def test_two_types_with_the_same_name_are_refused(self):
        response = self.create(children=[{"name": "Layer"}, {"name": "layer"}])

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Category.objects.exists())

    def test_update_renames_adds_and_removes_types(self):
        category = self.create().json()["category"]
        layer = next(child for child in category["children"] if child["name"] == "Layer")

        response = self.client.patch(
            f"{CATEGORIES}{category['id']}/",
            {
                "name": "Whole cakes",
                "is_active": False,
                "children": [{"id": layer["id"], "name": "Layered"}, {"name": "Tart"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        updated = response.json()["category"]
        self.assertEqual(updated["name"], "Whole cakes")
        self.assertFalse(updated["is_active"])
        self.assertEqual([child["name"] for child in updated["children"]], ["Layered", "Tart"])
        self.assertEqual(
            next(child for child in updated["children"] if child["name"] == "Layered")["id"],
            layer["id"],
        )

    def test_a_partial_update_leaves_the_types_alone(self):
        category = self.create().json()["category"]

        response = self.client.patch(
            f"{CATEGORIES}{category['id']}/", {"is_active": False}, format="json"
        )

        self.assertEqual(len(response.json()["category"]["children"]), 2)

    def test_hiding_a_category_hides_its_types_and_their_products_from_the_website(self):
        cakes = self.make_category("Cakes")
        layer = self.make_category("Layer", parent=cakes)
        product, _variant = self.make_product(category=layer)
        public = "/api/v1/products/"
        self.assertEqual(self.client.get(public).json()["count"], 1)

        self.client.patch(f"{CATEGORIES}{cakes.id}/", {"is_active": False}, format="json")

        layer.refresh_from_db()
        self.assertFalse(layer.is_active)
        self.assertEqual(self.client.get(public).json()["count"], 0)
        self.assertEqual(self.client.get(f"{public}{product.slug}/").status_code, 404)

        shown = self.client.patch(
            f"{CATEGORIES}{cakes.id}/",
            {"is_active": True, "children": [{"id": layer.id, "name": "Layer"}, {"name": "Tart"}]},
            format="json",
        )

        self.assertTrue(all(child["is_active"] for child in shown.json()["category"]["children"]))
        self.assertEqual(self.client.get(public).json()["count"], 1)

    def test_a_type_added_to_a_hidden_category_starts_hidden(self):
        response = self.create(is_active=False)

        children = response.json()["category"]["children"]
        self.assertEqual(len(children), 2)
        self.assertFalse(any(child["is_active"] for child in children))

    def test_a_type_with_products_cannot_be_removed(self):
        cakes = self.make_category("Cakes")
        layer = self.make_category("Layer", parent=cakes)
        self.make_product(category=layer)

        response = self.client.patch(f"{CATEGORIES}{cakes.id}/", {"children": []}, format="json")

        self.assertEqual(response.status_code, 409)
        self.assertTrue(Category.objects.filter(pk=layer.id).exists())

    def test_a_type_from_another_category_is_refused(self):
        cakes = self.make_category("Cakes")
        other = self.make_category("Tarts")
        stray = self.make_category("Fruit", parent=other)

        response = self.client.patch(
            f"{CATEGORIES}{cakes.id}/",
            {"children": [{"id": stray.id, "name": "Stolen"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        stray.refresh_from_db()
        self.assertEqual(stray.name, "Fruit")
        self.assertEqual(stray.parent_id, other.id)

    def test_delete_removes_the_category_and_its_types(self):
        category = self.create().json()["category"]

        response = self.client.delete(f"{CATEGORIES}{category['id']}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Category.objects.exists())

    def test_a_category_with_products_cannot_be_deleted(self):
        cakes = self.make_category("Cakes")
        layer = self.make_category("Layer", parent=cakes)
        self.make_product(category=layer)

        response = self.client.delete(f"{CATEGORIES}{cakes.id}/")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Category.objects.count(), 2)

    def test_a_photo_that_was_never_uploaded_is_refused(self):
        for image in [
            "/media/uploads/2026/01/missing.png",
            "/media/../config/settings/base.py",
            "https://example.com/cake.png",
        ]:
            with self.subTest(image=image):
                response = self.create(image=image)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.first_error(response)["field"], "image")
        self.assertFalse(Category.objects.exists())

    def test_a_type_cannot_be_opened_as_a_category(self):
        cakes = self.make_category("Cakes")
        layer = self.make_category("Layer", parent=cakes)

        self.assertEqual(self.client.get(f"{CATEGORIES}{layer.id}/").status_code, 404)


class ProductTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        self.cakes = self.make_category("Cakes")
        self.layer = self.make_category("Layer", parent=self.cakes)

    def body(self, **overrides):
        body = {
            "name": "Honey cake",
            "category_id": self.cakes.id,
            "type_id": self.layer.id,
            "description": "Eight layers.",
            "price": "48.00",
            "variants": [
                {"name": "Small", "quantity": 4},
                {"name": "Large", "price": "72.00", "quantity": 2, "sku": "honey-l"},
            ],
        }
        body.update(overrides)
        return body

    def create(self, **overrides):
        return self.client.post(PRODUCTS, self.body(**overrides), format="json")

    def test_create_with_sizes_stock_and_photos(self):
        first, second = self.upload(), self.upload()

        response = self.create(images=[first, second])

        self.assertEqual(response.status_code, 201, response.content)
        product = response.json()["product"]
        self.assertEqual(product["slug"], "honey-cake")
        self.assertEqual(product["category_id"], self.cakes.id)
        self.assertEqual(product["type_id"], self.layer.id)
        self.assertEqual(product["type_name"], "Layer")
        self.assertEqual(product["image"], first)
        self.assertEqual(product["images"], [first, second])
        sizes = {size["name"]: size for size in product["variants"]}
        self.assertEqual(sizes["Small"]["sku"], "HONEY-CAKE-SMALL")
        self.assertIsNone(sizes["Small"]["price"])
        self.assertEqual(sizes["Small"]["effective_price"], "48.00")
        self.assertEqual(sizes["Small"]["quantity"], 4)
        self.assertEqual(sizes["Large"]["sku"], "honey-l")
        self.assertEqual(sizes["Large"]["effective_price"], "72.00")
        self.assertEqual(sizes["Large"]["available"], 2)

    def test_sizes_keep_the_order_they_were_entered_in(self):
        product = self.create().json()["product"]
        entered = [size["name"] for size in self.body()["variants"]]
        self.assertEqual([size["name"] for size in product["variants"]], entered)

        reordered = [{"id": size["id"], "name": size["name"]} for size in product["variants"]][::-1]
        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/", {"variants": reordered}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            [size["name"] for size in response.json()["product"]["variants"]], entered[::-1]
        )
        public = self.client.get(f"/api/v1/products/{product['slug']}/").json()
        self.assertEqual([size["name"] for size in public["variants"]], entered[::-1])

    def test_a_product_can_sit_directly_in_a_category(self):
        product = self.create(type_id=None).json()["product"]

        self.assertEqual(product["category_id"], self.cakes.id)
        self.assertIsNone(product["type_id"])

    def test_create_needs_at_least_one_size(self):
        for variants in ([], None):
            with self.subTest(variants=variants):
                body = self.body()
                if variants is None:
                    del body["variants"]
                else:
                    body["variants"] = variants
                response = self.client.post(PRODUCTS, body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.first_error(response)["field"], "variants")
        self.assertFalse(Product.objects.exists())

    def test_invalid_bodies_are_refused_and_nothing_is_saved(self):
        other = self.make_category("Tarts")
        stray = self.make_category("Fruit", parent=other)
        cases = {
            "price": {"price": "0"},
            "compare_at_price": {"compare_at_price": "40.00"},
            "category_id": {"category_id": self.layer.id, "type_id": None},
            "type_id": {"type_id": stray.id},
            "variants": {"variants": [{"name": "Small"}, {"name": "small"}]},
            "name": {"name": "   "},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self.create(**overrides)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(self.first_error(response)["field"].split(".")[0], field)
        self.assertFalse(Product.objects.exists())
        self.assertFalse(ProductVariant.objects.exists())

    def test_a_sku_used_by_another_product_is_refused(self):
        self.create()

        response = self.create(name="Other cake", variants=[{"name": "Large", "sku": "HONEY-L"}])

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Product.objects.count(), 1)

    def test_two_products_with_the_same_name_get_different_slugs_and_skus(self):
        first = self.create(variants=[{"name": "Small"}]).json()["product"]
        second = self.create(variants=[{"name": "Small"}]).json()["product"]

        self.assertNotEqual(first["slug"], second["slug"])
        self.assertNotEqual(first["variants"][0]["sku"], second["variants"][0]["sku"])

    def test_update_changes_fields_sizes_and_photos(self):
        photo = self.upload()
        product = self.create(images=[photo]).json()["product"]
        small = next(size for size in product["variants"] if size["name"] == "Small")

        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/",
            {
                "name": "Honey cake, new",
                "price": "50.00",
                "compare_at_price": "60.00",
                "is_active": False,
                "images": [],
                "variants": [
                    {"id": small["id"], "name": "Small", "quantity": 9, "is_active": False},
                    {"name": "Medium", "quantity": 1},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        updated = response.json()["product"]
        self.assertEqual(updated["name"], "Honey cake, new")
        self.assertEqual(updated["slug"], "honey-cake")
        self.assertEqual(updated["compare_at_price"], "60.00")
        self.assertFalse(updated["is_active"])
        self.assertEqual(updated["images"], [])
        sizes = {size["name"]: size for size in updated["variants"]}
        self.assertEqual(set(sizes), {"Small", "Medium"})
        self.assertEqual(sizes["Small"]["id"], small["id"])
        self.assertEqual(sizes["Small"]["sku"], small["sku"])
        self.assertEqual(sizes["Small"]["quantity"], 9)
        self.assertFalse(sizes["Small"]["is_active"])

    def test_a_partial_update_keeps_sizes_photos_and_category(self):
        photo = self.upload()
        product = self.create(images=[photo]).json()["product"]

        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/", {"is_active": False}, format="json"
        )

        updated = response.json()["product"]
        self.assertFalse(updated["is_active"])
        self.assertEqual(updated["images"], [photo])
        self.assertEqual(len(updated["variants"]), 2)
        self.assertEqual(updated["type_id"], self.layer.id)

    def test_changing_the_category_drops_the_old_type(self):
        tarts = self.make_category("Tarts")
        product = self.create().json()["product"]

        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/", {"category_id": tarts.id}, format="json"
        )

        updated = response.json()["product"]
        self.assertEqual(updated["category_id"], tarts.id)
        self.assertIsNone(updated["type_id"])

    def test_lowering_the_price_below_the_original_price_rule_is_refused(self):
        product = self.create(compare_at_price="60.00").json()["product"]

        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/", {"price": "65.00"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.first_error(response)["field"], "compare_at_price")

    def test_a_size_on_an_open_order_cannot_be_removed_or_cut_below_what_is_held(self):
        product, variant = self.make_product(category=self.layer, stock=5)
        self.make_order(variant, quantity=3)
        url = f"{PRODUCTS}{product.id}/"

        removed = self.client.patch(url, {"variants": [{"name": "Other"}]}, format="json")
        cut = self.client.patch(
            url, {"variants": [{"id": variant.id, "name": "Small", "quantity": 2}]}, format="json"
        )

        self.assertEqual(removed.status_code, 409)
        self.assertEqual(cut.status_code, 400)
        self.assertEqual(self.first_error(cut)["code"], "below_reserved")
        self.assertEqual(list(product.variants.values_list("name", flat=True)), ["Small"])
        self.assertEqual(InventoryItem.objects.get(variant=variant).quantity, 5)

    def test_a_size_from_another_product_is_refused(self):
        _other, stray = self.make_product("Other cake", category=self.cakes)
        product = self.create().json()["product"]

        response = self.client.patch(
            f"{PRODUCTS}{product['id']}/",
            {"variants": [{"id": stray.id, "name": "Stolen"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        stray.refresh_from_db()
        self.assertEqual(stray.name, "Small")

    def test_delete_removes_the_product(self):
        product = self.create().json()["product"]

        response = self.client.delete(f"{PRODUCTS}{product['id']}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Product.objects.exists())
        self.assertFalse(InventoryItem.objects.exists())

    def test_a_product_on_an_open_order_cannot_be_deleted(self):
        product, variant = self.make_product(category=self.layer)
        self.make_order(variant)

        response = self.client.delete(f"{PRODUCTS}{product.id}/")

        self.assertEqual(response.status_code, 409)
        self.assertTrue(Product.objects.filter(pk=product.id).exists())

    def test_missing_products_are_not_found(self):
        self.assertEqual(self.client.get(f"{PRODUCTS}999999/").status_code, 404)
        self.assertEqual(self.client.delete(f"{PRODUCTS}999999/").status_code, 404)


class InventoryTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        self.product, self.variant = self.make_product(stock=5)
        self.item = InventoryItem.objects.get(variant=self.variant)

    def test_list_shows_what_is_on_hand_held_and_available(self):
        self.make_order(self.variant, quantity=3)

        items = self.client.get(INVENTORY).json()["items"]

        self.assertEqual(len(items), 1)
        row = items[0]
        self.assertEqual(row["product_name"], "Honey cake")
        self.assertEqual(row["variant_name"], "Small")
        self.assertEqual((row["quantity"], row["reserved"], row["available"]), (5, 3, 2))
        self.assertTrue(row["low"])

    def test_stock_can_be_set(self):
        response = self.client.patch(
            f"{INVENTORY}{self.item.id}/", {"quantity": 40}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["item"]["quantity"], 40)
        self.assertFalse(response.json()["item"]["low"])

    def test_stock_cannot_go_below_what_open_orders_hold_or_below_zero(self):
        self.make_order(self.variant, quantity=3)

        below_held = self.client.patch(
            f"{INVENTORY}{self.item.id}/", {"quantity": 2}, format="json"
        )
        negative = self.client.patch(f"{INVENTORY}{self.item.id}/", {"quantity": -1}, format="json")
        words = self.client.patch(f"{INVENTORY}{self.item.id}/", {"quantity": "lots"}, format="json")

        self.assertEqual(below_held.status_code, 400)
        self.assertEqual(self.first_error(below_held)["code"], "below_reserved")
        self.assertEqual(negative.status_code, 400)
        self.assertEqual(words.status_code, 400)
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, 5)
