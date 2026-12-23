from decimal import Decimal
from django.conf import settings
from django.db import models
from .order import Order


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Cash at Counter"
        BKASH = "BKASH", "bKash"
        NAGAD = "NAGAD", "Nagad"
        ROCKET = "ROCKET", "Rocket"
        BANK_CARD = "BANK_CARD", "Bank / Card"

    class PaymentStatus(models.TextChoices):
        PENDING_CASH = "PENDING_CASH", "Pending Cash"
        PENDING_ONLINE = "PENDING_ONLINE", "Pending Online Payment"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Payment Failed"
        PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "Partially Refunded (Cash Out)"

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name="payment"
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2)
    cash_refunded_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    payment_method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.CASH
    )
    payment_status = models.CharField(
        max_length=25,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING_CASH
    )
    gateway_txn_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handled_payments"
    )
    paid_at = models.DateTimeField(null=True, blank=True, db_index=True)

    @property
    def net_revenue(self):
        return self.paid_amount - self.cash_refunded_amount

    def __str__(self):
        return f"Payment {self.order.order_token} - {self.net_revenue} BDT ({self.payment_status})"