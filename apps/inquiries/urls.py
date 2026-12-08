from django.urls import path

from apps.inquiries.views import InquiryCreateView

urlpatterns = [
    path("", InquiryCreateView.as_view(), name="inquiry-create"),
]
