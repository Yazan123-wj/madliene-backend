from apps.inventory.models import InventoryItem


def available_quantity(variant) -> int:
    try:
        inventory = variant.inventory
    except InventoryItem.DoesNotExist:
        return 0
    return max(inventory.quantity - inventory.reserved, 0)
