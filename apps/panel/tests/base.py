import io
import shutil
import tempfile
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from apps.cart.models import Cart, CartItem
from apps.categories.models import Category
from apps.inventory.models import InventoryItem
from apps.orders.services import create_order_from_cart
from apps.products.models import Product, ProductVariant
from apps.shipping.models import ShippingMethod
from apps.users.models import User

PASSWORD = "Sugar-and-Flour-42"
ADDRESS = {
    "full_name": "Test Customer",
    "line1": "1 Test Street",
    "line2": "",
    "city": "Testville",
    "region": "",
    "postal_code": "00000",
    "country": "JO",
    "phone": "",
}


def photo(name="cake.png", image_format="PNG", size=(40, 30)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 160, 90)).save(buffer, image_format)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class PanelTestCase(APITestCase):
    """Signs a staff member in the way the panel does and isolates uploaded files."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_root = tempfile.mkdtemp(prefix="madeliene-test-media-")
        cls._media_override = override_settings(
            MEDIA_ROOT=cls._media_root,
            # The real hasher is slow on purpose, which only slows the tests down.
            PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
        )
        cls._media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._media_override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_user(
            email="staff@example.com",
            password=PASSWORD,
            is_staff=True,
            first_name="Sam",
            last_name="Staff",
        )
        self.client = self.panel_client()

    def panel_client(self):
        client = APIClient()
        client.credentials(HTTP_X_PANEL_REQUEST="1")
        return client

    def sign_in(self, client=None, email="staff@example.com", password=PASSWORD):
        client = client or self.client
        return client.post(
            "/api/v1/admin/auth/login/", {"email": email, "password": password}, format="json"
        )

    def first_error(self, response):
        return response.json()["errors"][0]

    def upload(self, client=None, **kwargs):
        client = client or self.client
        response = client.post(
            "/api/v1/admin/uploads/", {"file": photo(**kwargs)}, format="multipart"
        )
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["url"]

    def make_category(self, name="Cakes", parent=None):
        return Category.objects.create(name=name, parent=parent)

    def make_product(self, name="Honey cake", category=None, stock=10, price="48.00"):
        category = category or self.make_category()
        product = Product.objects.create(name=name, category=category, price=Decimal(price))
        variant = ProductVariant.objects.create(
            product=product, sku=f"{product.slug}-small".upper(), name="Small"
        )
        InventoryItem.objects.filter(variant=variant).update(quantity=stock)
        return product, variant

    def make_order(self, variant, quantity=2, user=None, email="buyer@example.com"):
        method, _created = ShippingMethod.objects.get_or_create(
            name="Courier", defaults={"price": Decimal("5.00")}
        )
        cart = Cart.objects.create()
        CartItem.objects.create(cart=cart, variant=variant, quantity=quantity)
        return create_order_from_cart(
            cart=cart,
            email=email,
            shipping_method_id=method.id,
            address=ADDRESS,
            user=user,
        )
