from django.urls import path

from apps.promotions.views import PromotionQuoteView

urlpatterns = [
    path("quote/", PromotionQuoteView.as_view(), name="promotion-quote"),
]
