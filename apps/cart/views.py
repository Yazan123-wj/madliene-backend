from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart.serializers import AddCartItemSerializer, CartSerializer, UpdateCartItemSerializer
from apps.cart.services import add_item, get_cart, remove_item, update_item
from config.exceptions import DomainError


class CartView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        cart = get_cart(request, create=True)
        return Response(CartSerializer(cart, context={"request": request}).data)


class CartItemListView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = AddCartItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = get_cart(request, create=True)
        cart = add_item(
            cart,
            serializer.validated_data["variant_id"],
            serializer.validated_data["quantity"],
        )
        return Response(CartSerializer(cart, context={"request": request}).data)


class CartItemDetailView(APIView):
    permission_classes = [AllowAny]

    def patch(self, request, item_id):
        serializer = UpdateCartItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = get_cart(request, create=False)
        if cart is None:
            raise DomainError("No cart was found.", code="not_found", status=404)
        cart = update_item(cart, item_id, serializer.validated_data["quantity"])
        return Response(CartSerializer(cart, context={"request": request}).data)

    def delete(self, request, item_id):
        cart = get_cart(request, create=False)
        if cart is None:
            raise DomainError("No cart was found.", code="not_found", status=404)
        cart = remove_item(cart, item_id)
        return Response(CartSerializer(cart, context={"request": request}).data)
