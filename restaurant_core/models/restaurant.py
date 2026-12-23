import uuid
from django.db import models


def generate_qr_slug():
    return f"t-{uuid.uuid4().hex[:8]}"


class Restaurant(models.Model):
    name = models.CharField(max_length=255)
    logo = models.ImageField(upload_to="restaurant_logos/", null=True, blank=True)
    banner = models.ImageField(upload_to="restaurant_banners/", null=True, blank=True)
    address = models.TextField()
    is_self_service = models.BooleanField(
        default=False,
        help_text="True = Counter pickup alert; False = Surprise waiter delivery",
    )
    is_active = models.BooleanField(default=True)

    # Dynamic Multi-Tenant bKash Settings (Optional)
    bkash_enabled = models.BooleanField(
        default=False,
        help_text="Enable bKash online payment for this restaurant",
    )
    bkash_is_sandbox = models.BooleanField(
        default=True,
        help_text="True = Sandbox mode; False = Live production mode",
    )
    bkash_app_key = models.CharField(max_length=255, blank=True, default="")
    bkash_app_secret = models.CharField(max_length=255, blank=True, default="")
    bkash_username = models.CharField(max_length=255, blank=True, default="")
    bkash_password = models.CharField(max_length=255, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def has_bkash_credentials(self):
        return all([
            self.bkash_app_key,
            self.bkash_app_secret,
            self.bkash_username,
            self.bkash_password,
        ])

    @property
    def is_bkash_ready(self):
        return bool(self.bkash_enabled and self.has_bkash_credentials)

    def __str__(self):
        return self.name


class RestaurantTable(models.Model):
    class LiveStatus(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available (Clean & Ready)"
        BROWSING = "BROWSING", "Occupied / Browsing"
        CASH_REQUEST = "CASH_REQUEST", "Cash Payment Request"
        IN_PROCESS = "IN_PROCESS", "In Process (Cooking)"
        SERVED = "SERVED", "Served"
        NEEDS_CLEANING = "NEEDS_CLEANING", "Needs Cleaning"

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="tables",
    )
    table_number = models.CharField(max_length=50)
    static_qr_slug = models.CharField(
        max_length=32,
        unique=True,
        default=generate_qr_slug,
        editable=False,
    )
    live_status = models.CharField(
        max_length=20,
        choices=LiveStatus.choices,
        default=LiveStatus.AVAILABLE,
    )
    status_updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("restaurant", "table_number")
        ordering = ["id"]

    def __str__(self):
        return f"{self.restaurant.name} - {self.table_number} ({self.get_live_status_display()})"