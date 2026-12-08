from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.promotions.models import Promotion
from apps.promotions.serializers import BannerSerializer, PromotionQuoteSerializer
from apps.promotions.services import active_banners, quote_discount
from config.utils import money


class BannerViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = BannerSerializer
    pagination_class = None

    def get_queryset(self):
        return active_banners()


class PromotionQuoteView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PromotionQuoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"].strip()
        subtotal = serializer.validated_data["subtotal"]
        promotion = Promotion.objects.filter(code__iexact=code).first()
        discount = quote_discount(promotion, subtotal)
        return Response(
            {
                "code": promotion.code,
                "name": promotion.name,
                "discount_total": f"{discount:.2f}",
                "subtotal": f"{money(subtotal):.2f}",
            }
        )
