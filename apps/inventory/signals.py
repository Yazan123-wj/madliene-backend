from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.inventory.models import InventoryItem
from apps.products.models import ProductVariant


@receiver(post_save, sender=ProductVariant)
def ensure_inventory(sender, instance, created, **kwargs):
    if created:
        InventoryItem.objects.get_or_create(variant=instance)
