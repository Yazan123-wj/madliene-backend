from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.cart.services import get_cart
from apps.orders.models import Order
from apps.orders.serializers import CheckoutSerializer, OrderSerializer
from apps.orders.services import create_order_from_cart
from config.exceptions import DomainError


class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related("items")

    def create(self, request, *args, **kwargs):
        serializer = CheckoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        cart = get_cart(request, create=False)
        if cart is None:
            raise DomainError("Your cart is empty.", code="empty_cart")
        data = serializer.validated_data
        order = create_order_from_cart(
            cart=cart,
            email=data.get("email", ""),
            shipping_method_id=data["shipping_method_id"],
            address=data["shipping_address"],
            promotion_code=data.get("promotion_code", ""),
            user=request.user,
        )
        order = self.get_serializer(order)
        return Response(order.data, status=status.HTTP_201_CREATED)
