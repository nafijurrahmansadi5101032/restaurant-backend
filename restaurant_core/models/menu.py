from django.db import models
from .restaurant import Restaurant


class Category(models.Model):
    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="categories"
    )
    name = models.CharField(max_length=120, unique=False)
    image = models.ImageField(upload_to="categories/", null=True, blank=True)
    display_order = models.PositiveIntegerField(
        default=1,
        help_text="1 = Light Bites, 2 = Snacks, 3 = Heavy Meals"
    )
    is_deleted = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Categories"
        constraints = [
        models.UniqueConstraint(
            fields=["restaurant", "name"],
            condition=models.Q(is_deleted=False),
            name="unique_active_category_per_restaurant",
            )
        ]
        ordering = ["display_order", "id"]

    def __str__(self):
        return f"{self.restaurant.name} - {self.name}"


class MenuItem(models.Model):
    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="menu_items"
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="items"
    )
    name = models.CharField(max_length=200)
    image = models.ImageField(upload_to="menu_items/", null=True, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    prep_time_minutes = models.PositiveIntegerField(default=15)
    display_order = models.PositiveIntegerField(default=1)
    is_available = models.BooleanField(
        default=True,
        help_text="False shows 'Fresh Batch Coming Soon' on QR menu"
    )
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return f"{self.name} ({self.price} BDT)"