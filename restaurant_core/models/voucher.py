from decimal import Decimal
from django.db import models
from django.utils import timezone
from .restaurant import Restaurant


class Voucher(models.Model):
    class DiscountType(models.TextChoices):
        FIXED = "FIXED", "Fixed Amount (BDT)"
        PERCENT = "PERCENT", "Percentage (%)"

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="vouchers",
    )
    code = models.CharField(max_length=40)  # e.g., SAVE20, EID50
    discount_type = models.CharField(
        max_length=10,
        choices=DiscountType.choices,
        default=DiscountType.FIXED,
    )
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    max_uses = models.PositiveIntegerField(
        null=True, blank=True, help_text="Blank = Unlimited uses"
    )
    used_count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("restaurant", "code")
        ordering = ["-id"]

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @property
    def is_valid_now(self):
        if not self.is_active:
            return False
        if self.expires_at and self.expires_at <= timezone.now():
            return False
        if self.max_uses is not None and self.used_count >= self.max_uses:
            return False
        return True

    def calculate_discount(self, subtotal: Decimal) -> Decimal:
        if subtotal < self.min_order_amount:
            return Decimal("0.00")
        if self.discount_type == self.DiscountType.FIXED:
            return min(self.discount_value, subtotal)
        discount = (subtotal * self.discount_value) / Decimal("100.00")
        return min(discount.quantize(Decimal("0.01")), subtotal)

    def __str__(self):
        return f"{self.restaurant.name} - {self.code}"