from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.services import public_payment_config


class PaymentConfigView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(public_payment_config())
