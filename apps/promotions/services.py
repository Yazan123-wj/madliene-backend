from decimal import Decimal

from django.utils import timezone

from apps.promotions.models import Banner, Promotion
from config.exceptions import DomainError
from config.utils import money


def active_banners():
    return Banner.objects.filter(is_active=True)


def quote_discount(promotion, subtotal):
    if promotion is None or not promotion.is_active:
        raise DomainError(
            "That discount code is not valid.",
            field="promotion_code",
            code="invalid",
        )

    now = timezone.now()
    if promotion.starts_at and promotion.starts_at > now:
        raise DomainError(
            "That discount code is not active yet.",
            field="promotion_code",
            code="inactive",
        )
    if promotion.ends_at and promotion.ends_at < now:
        raise DomainError(
            "That discount code has expired.",
            field="promotion_code",
            code="expired",
        )
    if promotion.usage_limit is not None and promotion.times_used >= promotion.usage_limit:
        raise DomainError(
            "That discount code has been fully used.",
            field="promotion_code",
            code="exhausted",
        )
    if subtotal < promotion.minimum_subtotal:
        raise DomainError(
            "The order does not meet the minimum for this code.",
            field="promotion_code",
            code="minimum_not_met",
        )

    if promotion.discount_type == Promotion.DiscountType.PERCENT:
        return money(Decimal(subtotal) * promotion.discount_value / Decimal("100"))
    return money(min(promotion.discount_value, subtotal))
