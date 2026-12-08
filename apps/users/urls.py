from django.urls import path

from apps.users.views import (
    AddressDetailView,
    AddressListCreateView,
    LoginView,
    LogoutView,
    MeView,
    RegisterView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("addresses/", AddressListCreateView.as_view(), name="auth-addresses"),
    path("addresses/<int:address_id>/", AddressDetailView.as_view(), name="auth-address-detail"),
]
