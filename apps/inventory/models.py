from django.core.exceptions import ValidationError
from django.db import models


class InventoryItem(models.Model):
    variant = models.OneToOneField(
        "products.ProductVariant",
        related_name="inventory",
        on_delete=models.CASCADE,
    )
    quantity = models.PositiveIntegerField(default=0)
    reserved = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["variant_id"]

    def __str__(self):
        return f"{self.variant} · {self.quantity} on hand"

    def clean(self):
        if self.reserved > self.quantity:
            raise ValidationError({"reserved": "Reserved stock cannot exceed quantity on hand."})
