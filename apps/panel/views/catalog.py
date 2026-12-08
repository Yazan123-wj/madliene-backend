from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response

from apps.categories.models import Category
from apps.inventory.models import InventoryItem
from apps.panel.serializers import (
    CategoryWriteSerializer,
    InventoryWriteSerializer,
    ProductWriteSerializer,
    category_payload,
    inventory_payload,
    product_payload,
)
from apps.panel.services import (
    delete_category,
    delete_product,
    product_counts,
    save_category,
    save_product,
    set_stock,
)
from apps.panel.views.base import PanelView
from apps.products.models import Product


def _categories():
    return Category.objects.filter(parent__isnull=True).prefetch_related("children").order_by("name")


def _products():
    return Product.objects.select_related("category__parent").prefetch_related(
        "images", "variants__inventory"
    )


def _inventory():
    return InventoryItem.objects.select_related("variant__product").prefetch_related(
        "variant__product__images"
    )


class CategoryListView(PanelView):
    def get(self, request):
        counts = product_counts()
        return Response(
            {"categories": [category_payload(category, counts) for category in _categories()]}
        )

    def post(self, request):
        serializer = CategoryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = save_category(None, serializer.validated_data)
        category = _categories().get(pk=category.pk)
        return Response(
            {"category": category_payload(category, product_counts())},
            status=status.HTTP_201_CREATED,
        )


class CategoryDetailView(PanelView):
    def get(self, request, category_id):
        category = get_object_or_404(_categories(), pk=category_id)
        return Response({"category": category_payload(category, product_counts())})

    def patch(self, request, category_id):
        category = get_object_or_404(_categories(), pk=category_id)
        serializer = CategoryWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        save_category(category, serializer.validated_data)
        category = _categories().get(pk=category_id)
        return Response({"category": category_payload(category, product_counts())})

    def delete(self, request, category_id):
        category = get_object_or_404(_categories(), pk=category_id)
        delete_category(category)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductListView(PanelView):
    def get(self, request):
        return Response({"products": [product_payload(product) for product in _products()]})

    def post(self, request):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = save_product(None, serializer.validated_data)
        return Response(
            {"product": product_payload(_products().get(pk=product.pk))},
            status=status.HTTP_201_CREATED,
        )


class ProductDetailView(PanelView):
    def get(self, request, product_id):
        product = get_object_or_404(_products(), pk=product_id)
        return Response({"product": product_payload(product)})

    def patch(self, request, product_id):
        product = get_object_or_404(_products(), pk=product_id)
        serializer = ProductWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        save_product(product, serializer.validated_data)
        return Response({"product": product_payload(_products().get(pk=product_id))})

    def delete(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        delete_product(product)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InventoryListView(PanelView):
    def get(self, request):
        items = _inventory().order_by("variant__product__name", "variant__name")
        return Response({"items": [inventory_payload(item) for item in items]})


class InventoryDetailView(PanelView):
    def patch(self, request, item_id):
        item = get_object_or_404(InventoryItem, pk=item_id)
        serializer = InventoryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_stock(item, serializer.validated_data["quantity"])
        return Response({"item": inventory_payload(_inventory().get(pk=item_id))})
