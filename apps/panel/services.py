from django.db import transaction
from django.db.models import Count
from django.utils.text import slugify

from apps.categories.models import Category
from apps.inventory.models import InventoryItem
from apps.panel.media import stored_name
from apps.products.models import Product, ProductImage, ProductVariant
from config.exceptions import DomainError


def product_counts():
    """How many products sit directly in each category."""
    rows = Product.objects.values("category_id").annotate(total=Count("id"))
    return {row["category_id"]: row["total"] for row in rows}


# --- Categories -----------------------------------------------------------


def _reject_duplicate_name(name, *, parent, exclude_id=None):
    clash = Category.objects.filter(name__iexact=name, parent=parent)
    if exclude_id is not None:
        clash = clash.exclude(pk=exclude_id)
    if clash.exists():
        raise DomainError(
            f"Another {'type' if parent else 'category'} is already called {name}.",
            field="children" if parent else "name",
            code="duplicate",
        )


@transaction.atomic
def save_category(category, data):
    creating = category is None
    if creating:
        category = Category(parent=None)
    if "name" in data:
        _reject_duplicate_name(data["name"], parent=None, exclude_id=category.pk)
        category.name = data["name"]
    if "description" in data:
        category.description = data["description"]
    if "image" in data:
        category.image = stored_name(data["image"])
    if "is_active" in data:
        category.is_active = data["is_active"]
    category.save()

    if "children" in data:
        existing = {child.id: child for child in category.children.all()}
        kept = set()
        for row in data["children"]:
            child_id = row.get("id")
            if child_id:
                child = existing.get(child_id)
                if child is None:
                    raise DomainError(
                        "One of the types belongs to another category.",
                        field="children",
                        code="invalid",
                    )
                kept.add(child_id)
                if child.name != row["name"]:
                    _reject_duplicate_name(row["name"], parent=category, exclude_id=child.pk)
                    child.name = row["name"]
                    child.save(update_fields=["name", "updated_at"])
            else:
                _reject_duplicate_name(row["name"], parent=category)
                Category.objects.create(
                    name=row["name"], parent=category, is_active=category.is_active
                )
        counts = product_counts()
        for child_id, child in existing.items():
            if child_id in kept:
                continue
            if counts.get(child_id):
                raise DomainError(
                    f"Move the products out of {child.name} before removing it.",
                    field="children",
                    code="in_use",
                    status=409,
                )
            child.delete()

    # Types have no switch of their own. They follow the category, so hiding it
    # hides every product inside it from the website.
    category.children.exclude(is_active=category.is_active).update(is_active=category.is_active)
    return category


@transaction.atomic
def delete_category(category):
    ids = [category.id, *category.children.values_list("id", flat=True)]
    if Product.objects.filter(category_id__in=ids).exists():
        raise DomainError(
            "This category still has products. Move or delete them first.",
            code="in_use",
            status=409,
        )
    if Category.objects.filter(parent_id__in=ids).exclude(pk__in=ids).exists():
        raise DomainError(
            "This category has nested types. Remove them first.",
            code="in_use",
            status=409,
        )
    category.children.all().delete()
    category.delete()


# --- Products -------------------------------------------------------------


def _resolve_category(category_id, type_id):
    category = Category.objects.filter(pk=category_id, parent__isnull=True).first()
    if category is None:
        raise DomainError("Choose a category.", field="category_id", code="invalid")
    if not type_id:
        return category
    child = Category.objects.filter(pk=type_id, parent=category).first()
    if child is None:
        raise DomainError(
            "That type does not belong to the chosen category.", field="type_id", code="invalid"
        )
    return child


def _unique_sku(product, name):
    base = (slugify(f"{product.slug}-{name}") or "sku").upper()[:56]
    sku = base
    index = 2
    while ProductVariant.objects.filter(sku__iexact=sku).exists():
        sku = f"{base}-{index}"
        index += 1
    return sku


def _set_quantity(variant, quantity):
    item, _created = InventoryItem.objects.select_for_update().get_or_create(variant=variant)
    if quantity < item.reserved:
        raise DomainError(
            f"{variant.name} has {item.reserved} held for open orders. "
            "Stock cannot go below that.",
            field="variants",
            code="below_reserved",
        )
    if item.quantity != quantity:
        item.quantity = quantity
        item.save(update_fields=["quantity", "updated_at"])


def _sync_variants(product, rows):
    existing = {variant.id: variant for variant in product.variants.all()}
    kept = set()
    for position, row in enumerate(rows):
        variant_id = row.get("id")
        sku = row.get("sku", "")
        if variant_id:
            variant = existing.get(variant_id)
            if variant is None:
                raise DomainError(
                    "One of the sizes belongs to another product.", field="variants", code="invalid"
                )
            kept.add(variant_id)
        else:
            variant = ProductVariant(product=product)
        if sku and sku.lower() != (variant.sku or "").lower():
            if ProductVariant.objects.filter(sku__iexact=sku).exclude(pk=variant.pk).exists():
                raise DomainError(
                    f"The SKU {sku} is already used by another size.",
                    field="variants",
                    code="duplicate",
                )
            variant.sku = sku
        elif not variant.sku:
            variant.sku = _unique_sku(product, row["name"])
        variant.name = row["name"]
        if "price" in row:
            variant.price = row["price"]
        variant.is_active = row.get("is_active", True)
        variant.position = position
        variant.save()
        if "quantity" in row:
            _set_quantity(variant, row["quantity"])

    for variant_id, variant in existing.items():
        if variant_id in kept:
            continue
        held = InventoryItem.objects.filter(variant=variant, reserved__gt=0).exists()
        if held:
            raise DomainError(
                f"{variant.name} is on an open order. Hide it instead of removing it.",
                field="variants",
                code="in_use",
                status=409,
            )
        variant.delete()


def _sync_images(product, paths):
    names = []
    for path in paths:
        name = stored_name(path, field="images")
        if name and name not in names:
            names.append(name)
    product.images.all().delete()
    ProductImage.objects.bulk_create(
        [
            ProductImage(product=product, image=name, alt_text=product.name, position=index)
            for index, name in enumerate(names)
        ]
    )


@transaction.atomic
def save_product(product, data):
    creating = product is None
    if creating:
        product = Product()
        if not data.get("variants"):
            raise DomainError("Add at least one size.", field="variants", code="required")

    if "category_id" in data:
        # Changing the category drops the old type unless a new one is sent with it.
        product.category = _resolve_category(data["category_id"], data.get("type_id"))
    elif "type_id" in data:
        parent_id = product.category.parent_id or product.category_id
        product.category = _resolve_category(parent_id, data["type_id"])

    for field in ("name", "description", "price", "compare_at_price", "is_active"):
        if field in data:
            setattr(product, field, data[field])
    if (
        product.compare_at_price is not None
        and product.price is not None
        and product.compare_at_price <= product.price
    ):
        raise DomainError(
            "The original price must be higher than the price.",
            field="compare_at_price",
            code="invalid",
        )
    product.save()

    if "images" in data:
        _sync_images(product, data["images"])
    if "variants" in data:
        _sync_variants(product, data["variants"])
    return product


@transaction.atomic
def delete_product(product):
    if InventoryItem.objects.filter(variant__product=product, reserved__gt=0).exists():
        raise DomainError(
            "This product is on an open order. Hide it from the website instead.",
            code="in_use",
            status=409,
        )
    product.delete()


# --- Inventory ------------------------------------------------------------


@transaction.atomic
def set_stock(item, quantity):
    item = InventoryItem.objects.select_for_update().select_related("variant").get(pk=item.pk)
    if quantity < item.reserved:
        raise DomainError(
            f"{item.reserved} are held for open orders. Stock cannot go below that.",
            field="quantity",
            code="below_reserved",
        )
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item
