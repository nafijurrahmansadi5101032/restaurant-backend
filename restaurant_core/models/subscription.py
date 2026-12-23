from decimal import Decimal
from django.db import models
from django.utils import timezone


class RestaurantSubscription(models.Model):
    restaurant = models.OneToOneField(
        "restaurant_core.Restaurant",
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    plan_name = models.CharField(max_length=100, default="Starter")
    max_tables = models.PositiveIntegerField(default=10)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("500.00"))
    starts_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "restaurant_core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_subscriptions",
    )
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_currently_active(self) -> bool:
        """
        Returns True only if the subscription is marked active,
        has started, and has not expired.
        """
        if not self.is_active:
            return False
        now = timezone.now()
        if self.starts_at and self.starts_at > now:
            return False
        if self.expires_at and self.expires_at <= now:
            return False
        return True

    def __str__(self):
        return f"{self.restaurant.name} - {self.plan_name} ({self.max_tables} tables)"