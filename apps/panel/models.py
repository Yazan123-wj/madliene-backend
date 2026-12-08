from django.conf import settings
from django.db import models


class PanelSession(models.Model):
    """A staff sign-in to the admin panel. Only a hash of the cookie value is stored."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="panel_sessions",
        on_delete=models.CASCADE,
    )
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Panel session for {self.user}"
