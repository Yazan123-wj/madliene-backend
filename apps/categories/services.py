from django.db.models import Prefetch

from apps.categories.models import Category


def active_categories():
    children = Category.objects.filter(is_active=True).order_by("name")
    return (
        Category.objects.filter(is_active=True)
        .select_related("parent")
        .prefetch_related(Prefetch("children", queryset=children))
        .order_by("name")
    )
