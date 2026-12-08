from django.urls import path

from apps.payments.views import PaymentConfigView

urlpatterns = [
    path("config/", PaymentConfigView.as_view(), name="payment-config"),
]
