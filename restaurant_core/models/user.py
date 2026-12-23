from django.contrib.auth.models import AbstractUser
from django.db import models
from .restaurant import Restaurant


class User(AbstractUser):
    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin (Platform Owner)"
        RESTAURANT_ADMIN = "RESTAURANT_ADMIN", "Restaurant Admin"
        MANAGER = "MANAGER", "Manager"
        CASHIER = "CASHIER", "Cashier"
        WAITER = "WAITER", "Waiter / Kitchen Helper"

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="staff",
        null=True,
        blank=True,
        help_text="Leave blank only for Super Admin"
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.RESTAURANT_ADMIN
    )
    permissions = models.JSONField(
        default=dict,
        blank=True,
        help_text="Dynamic per-user permissions configured by the Restaurant Admin"
    )

    def has_tenant_perm(self, perm_key: str) -> bool:
        """
        Checks whether the user has a specific tenant permission.
        Super Admin is strictly blocked; Restaurant Admin has full access.
        """
        if not self.is_active or self.role == self.Role.SUPER_ADMIN:
            return False
        if self.role == self.Role.RESTAURANT_ADMIN:
            return True
        return bool((self.permissions or {}).get(perm_key, False))

    def __str__(self):
        tenant = self.restaurant.name if self.restaurant else "Platform"
        return f"{self.username} ({self.role} - {tenant})"