from django.urls import path

from apps.users.views import WishlistDetailView, WishlistView

urlpatterns = [
    path("", WishlistView.as_view(), name="wishlist"),
    path("<int:product_id>/", WishlistDetailView.as_view(), name="wishlist-detail"),
]
