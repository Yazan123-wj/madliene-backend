from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from apps.inquiries.models import Inquiry
from apps.inquiries.serializers import InquirySerializer
from apps.panel.serializers import InquiryStatusSerializer
from apps.panel.views.base import PanelView

INQUIRY_LIST_LIMIT = 500


class InquiryListView(PanelView):
    def get(self, request):
        inquiries = Inquiry.objects.all()[:INQUIRY_LIST_LIMIT]
        return Response(
            {
                "inquiries": InquirySerializer(inquiries, many=True).data,
                "total": Inquiry.objects.count(),
            }
        )


class InquiryDetailView(PanelView):
    def patch(self, request, inquiry_id):
        inquiry = get_object_or_404(Inquiry, pk=inquiry_id)
        serializer = InquiryStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inquiry.status = serializer.validated_data["status"]
        inquiry.save(update_fields=["status", "updated_at"])
        return Response({"inquiry": InquirySerializer(inquiry).data})
