from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.decorators.cache import cache_control
from django.views.static import serve

admin.site.site_header = "Madeliene"
admin.site.site_title = "Madeliene admin"
admin.site.index_title = "Store administration"


@cache_control(public=True, max_age=60 * 60 * 24 * 30)
def media(request, path):
    """Serves uploaded photos, so the API needs no separate file host.

    They are public and never change once stored: each upload gets a new name.
    """
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls")),
    re_path(rf"^{settings.MEDIA_URL.strip('/')}/(?P<path>.*)$", media),
]
