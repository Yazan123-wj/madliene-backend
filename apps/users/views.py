from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart.services import attach_guest_cart
from apps.products.models import Product
from apps.users.models import Address, WishlistItem
from apps.users.serializers import (
    AddressSerializer,
    RegisterSerializer,
    UserSerializer,
    WishlistItemSerializer,
)
from apps.users.services import add_wishlist_item, save_address
from config.exceptions import DomainError


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token = Token.objects.create(user=user)
        attach_guest_cart(user, request.headers.get("X-Cart-Token"))
        return Response(
            {"token": token.key, "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        password = request.data.get("password", "")
        user = authenticate(request, username=email, password=password)
        if user is None or not user.is_active:
            raise AuthenticationFailed("Invalid email or password.")
        token, _created = Token.objects.get_or_create(user=user)
        attach_guest_cart(user, request.headers.get("X-Cart-Token"))
        return Response({"token": token.key, "user": UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class AddressListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        addresses = request.user.addresses.all()
        return Response(AddressSerializer(addresses, many=True).data)

    def post(self, request):
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        address = save_address(request.user, serializer.validated_data)
        return Response(AddressSerializer(address).data, status=status.HTTP_201_CREATED)


class AddressDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, address_id):
        address = get_object_or_404(Address, pk=address_id, user=request.user)
        address.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WishlistView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = (
            WishlistItem.objects.filter(user=request.user)
            .select_related("product__category")
            .prefetch_related("product__images")
        )
        return Response(WishlistItemSerializer(items, many=True, context={"request": request}).data)

    def post(self, request):
        product_id = request.data.get("product_id")
        product = Product.objects.filter(pk=product_id, is_active=True).first()
        if product is None:
            raise DomainError(
                "That product is not available.",
                field="product_id",
                code="not_found",
                status=404,
            )
        item = add_wishlist_item(request.user, product)
        item = (
            WishlistItem.objects.select_related("product__category")
            .prefetch_related("product__images")
            .get(pk=item.pk)
        )
        return Response(
            WishlistItemSerializer(item, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class WishlistDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, product_id):
        deleted, _ = WishlistItem.objects.filter(
            user=request.user,
            product_id=product_id,
        ).delete()
        if not deleted:
            raise DomainError(
                "That product is not on the wishlist.",
                field="product_id",
                code="not_found",
                status=404,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
