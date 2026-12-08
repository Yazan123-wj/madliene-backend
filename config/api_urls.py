from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.categories.views import CategoryViewSet
from apps.inventory.views import InventoryViewSet
from apps.products.views import ProductViewSet
from apps.promotions.views import BannerViewSet
from config.views import health

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("products", ProductViewSet, basename="product")
router.register("banners", BannerViewSet, basename="banner")
router.register("inventory", InventoryViewSet, basename="inventory")

urlpatterns = [
    path("health/", health, name="health"),
    path("", include(router.urls)),
    path("auth/", include("apps.users.urls")),
    path("cart/", include("apps.cart.urls")),
    path("wishlist/", include("apps.users.wishlist_urls")),
    path("orders/", include("apps.orders.urls")),
    path("shipping/", include("apps.shipping.urls")),
    path("payments/", include("apps.payments.urls")),
    path("promotions/", include("apps.promotions.urls")),
    path("inquiries/", include("apps.inquiries.urls")),
    path("admin/", include("apps.panel.urls")),
]
