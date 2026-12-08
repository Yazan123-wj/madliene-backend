from apps.users.models import Address, WishlistItem


def save_address(user, data):
    if data.get("is_default"):
        Address.objects.filter(user=user, is_default=True).update(is_default=False)
    return Address.objects.create(user=user, **data)


def add_wishlist_item(user, product):
    item, _created = WishlistItem.objects.get_or_create(user=user, product=product)
    return item
