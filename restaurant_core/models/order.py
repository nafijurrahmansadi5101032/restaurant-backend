from decimal import Decimal
import random
import string
from django.db import models
from .restaurant import Restaurant, RestaurantTable
from .menu import MenuItem


def generate_order_token():
    digits = "".join(random.choices(string.digits, k=3))
    letter = random.choice(string.ascii_uppercase)
    return f"#{letter}{digits}"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending Online Payment"
        AWAITING_CASH = "AWAITING_CASH", "Awaiting Cash Confirmation"
        IN_PROCESS = "IN_PROCESS", "In Process (Kitchen)"
        READY_FOR_PICKUP = "READY_FOR_PICKUP", "Ready for Pickup (Self-Service)"
        SERVED = "SERVED", "Served"
        ADJUSTED = "ADJUSTED", "Adjusted"
        CANCELLED = "CANCELLED", "Cancelled"

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="orders"
    )
    table = models.ForeignKey(
        RestaurantTable,
        on_delete=models.PROTECT,
        related_name="orders"
    )
    order_token = models.CharField(
        max_length=10,
        default=generate_order_token
    )
    status = models.CharField(
        max_length=25,
        choices=Status.choices,
        default=Status.AWAITING_CASH,
        db_index=True,
    )
    voucher_code = models.CharField(max_length=40, blank=True, default="")
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    kot_printed = models.BooleanField(default=False)
    estimated_ready_at = models.DateTimeField(null=True, blank=True)
    pickup_called_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.order_token} - {self.table.table_number} ({self.status})"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items"
    )
    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.PROTECT,
        related_name="order_items"
    )
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Locked price at the time of order"
    )
    special_note = models.CharField(
        max_length=255,
        blank=True,
        help_text="e.g. ঝাল কম (Less Spicy)"
    )

    def save(self, *args, **kwargs):
        if self.unit_price is None and self.menu_item:
            self.unit_price = self.menu_item.price
        super().save(*args, **kwargs)

    @property
    def subtotal(self):
        return self.quantity * self.unit_price

    def __str__(self):
        return f"{self.quantity}x {self.menu_item.name} ({self.order.order_token})"