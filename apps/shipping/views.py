from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shipping.serializers import ShippingMethodSerializer
from apps.shipping.services import active_shipping_methods


class ShippingMethodListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(ShippingMethodSerializer(active_shipping_methods(), many=True).data)
