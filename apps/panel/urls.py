from django.urls import path

from apps.panel.views import auth, catalog, inbox, orders, overview, site, store, uploads

urlpatterns = [
    path("auth/login/", auth.LoginView.as_view(), name="panel-login"),
    path("auth/logout/", auth.LogoutView.as_view(), name="panel-logout"),
    path("auth/refresh/", auth.RefreshView.as_view(), name="panel-refresh"),
    path("auth/me/", auth.MeView.as_view(), name="panel-me"),
    path("overview/", overview.OverviewView.as_view(), name="panel-overview"),
    path("categories/", catalog.CategoryListView.as_view(), name="panel-categories"),
    path(
        "categories/<int:category_id>/",
        catalog.CategoryDetailView.as_view(),
        name="panel-category",
    ),
    path("products/", catalog.ProductListView.as_view(), name="panel-products"),
    path("products/<int:product_id>/", catalog.ProductDetailView.as_view(), name="panel-product"),
    path("inventory/", catalog.InventoryListView.as_view(), name="panel-inventory"),
    path(
        "inventory/<int:item_id>/",
        catalog.InventoryDetailView.as_view(),
        name="panel-inventory-item",
    ),
    path("orders/", orders.OrderListView.as_view(), name="panel-orders"),
    path("orders/<int:order_id>/", orders.OrderDetailView.as_view(), name="panel-order"),
    path("promotions/", store.PromotionListView.as_view(), name="panel-promotions"),
    path(
        "promotions/<int:promotion_id>/",
        store.PromotionDetailView.as_view(),
        name="panel-promotion",
    ),
    path("shipping-methods/", store.ShippingMethodListView.as_view(), name="panel-shipping"),
    path(
        "shipping-methods/<int:method_id>/",
        store.ShippingMethodDetailView.as_view(),
        name="panel-shipping-method",
    ),
    path("customers/", store.CustomerListView.as_view(), name="panel-customers"),
    path(
        "customers/<int:customer_id>/",
        store.CustomerDetailView.as_view(),
        name="panel-customer",
    ),
    path("banners/", site.BannerListView.as_view(), name="panel-banners"),
    path("banners/order/", site.BannerOrderView.as_view(), name="panel-banner-order"),
    path("banners/<int:banner_id>/", site.BannerDetailView.as_view(), name="panel-banner"),
    path("inquiries/", inbox.InquiryListView.as_view(), name="panel-inquiries"),
    path("inquiries/<int:inquiry_id>/", inbox.InquiryDetailView.as_view(), name="panel-inquiry"),
    path("uploads/ticket/", uploads.UploadTicketView.as_view(), name="panel-upload-ticket"),
    path("uploads/", uploads.UploadView.as_view(), name="panel-upload"),
]
