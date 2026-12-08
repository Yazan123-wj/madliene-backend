import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User


class Command(BaseCommand):
    help = (
        "Creates the first admin panel account from PANEL_ADMIN_EMAIL and "
        "PANEL_ADMIN_PASSWORD. Does nothing when they are unset or the account exists."
    )

    def handle(self, *args, **options):
        email = os.environ.get("PANEL_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("PANEL_ADMIN_PASSWORD", "")
        if not email or not password:
            self.stdout.write("PANEL_ADMIN_EMAIL or PANEL_ADMIN_PASSWORD is not set. Skipping.")
            return
        if User.objects.filter(email__iexact=email).exists():
            self.stdout.write(f"{email} already exists. Its password was left unchanged.")
            return
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("PANEL_ADMIN_PASSWORD is too weak: " + " ".join(exc.messages)) from exc
        User.objects.create_superuser(email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Created the admin account {email}."))
