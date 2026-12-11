from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from hall.models import DiningTable
from orders.models import Order


class CashShift(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Ochiq smena"
        CLOSED = "closed", "Yopilgan smena"

    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cash_shifts",
        verbose_name="Kassir",
    )
    opened_at = models.DateTimeField("Ochilgan vaqt", default=timezone.now)
    closed_at = models.DateTimeField("Yopilgan vaqt", null=True, blank=True)
    opening_cash = models.DecimalField("Boshlang‘ich naqd pul", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    closing_cash_declared = models.DecimalField(
        "Smena oxirida sanalgan naqd pul",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField("Smena holati", max_length=15, choices=Status.choices, default=Status.OPEN)
    note = models.CharField("Smena izohi", max_length=255, blank=True)

    class Meta:
        ordering = ["-opened_at"]
        verbose_name = "Kassa smenasi"
        verbose_name_plural = "Kassa smenalari"

    def __str__(self):
        return f"Smena #{self.pk} — {self.cashier} ({self.get_status_display()})"

    @property
    def cash_sales(self):
        return sum(
            (p.amount for p in self.payments.filter(method=Payment.Method.CASH, is_refund=False)),
            Decimal("0.00"),
        )

    @property
    def card_and_digital_sales(self):
        return sum(
            (p.amount for p in self.payments.exclude(method=Payment.Method.CASH).filter(is_refund=False)),
            Decimal("0.00"),
        )

    @property
    def total_refunds(self):
        return sum(
            (p.amount for p in self.payments.filter(is_refund=True)),
            Decimal("0.00"),
        )

    @property
    def expected_cash_in_drawer(self):
        cash_refunds = sum(
            (p.amount for p in self.payments.filter(method=Payment.Method.CASH, is_refund=True)),
            Decimal("0.00"),
        )
        return self.opening_cash + self.cash_sales - cash_refunds

    @property
    def cash_difference(self):
        if self.closing_cash_declared is None:
            return Decimal("0.00")
        return self.closing_cash_declared - self.expected_cash_in_drawer


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Naqd pul"
        CARD = "card", "Bank kartasi (Uzcard / Humo / Visa)"
        CLICK = "click", "Click"
        PAYME = "payme", "Payme"
        TRANSFER = "transfer", "O‘tkazma"

    order = models.ForeignKey(
        Order,
        on_delete=models.PROTECT,
        related_name="payments",
        verbose_name="Buyurtma",
    )
    shift = models.ForeignKey(
        CashShift,
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
        verbose_name="Kassa smenasi",
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_payments",
        verbose_name="Qabul qilgan kassir",
    )
    method = models.CharField("To‘lov turi", max_length=20, choices=Method.choices, default=Method.CASH)
    amount = models.DecimalField("Summa", max_digits=12, decimal_places=2)
    payer_label = models.CharField(
        "To‘lovchi belgisi (Split bill uchun)",
        max_length=80,
        blank=True,
        help_text="Masalan: 1-mehmon, 2-mehmon yoki Umumiy chek",
    )
    is_refund = models.BooleanField("Qaytarilgan to‘lov (Refund)", default=False)
    transaction_ref = models.CharField("Chek / Tranzaksiya raqami", max_length=80, blank=True)
    created_at = models.DateTimeField("To‘lov vaqti", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "To‘lov"
        verbose_name_plural = "To‘lovlar"

    def __str__(self):
        prefix = "Qaytarish" if self.is_refund else "To‘lov"
        return f"{prefix}: {self.amount:,.0f} so‘m ({self.get_method_display()}) — {self.order.number}"

    def clean(self):
        if self.amount is not None and self.amount <= Decimal("0.00"):
            raise ValidationError({"amount": "To‘lov summasi 0 dan katta bo‘lishi shart."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
        self.order.recalculate_totals(save=True)

        # Agar buyurtma to'liq to'langan bo'lsa, buyurtmani avtomatik yopish va stolni bo'shatish mumkin
        if self.order.payment_status == Order.PaymentStatus.PAID and self.order.status != Order.Status.CLOSED:
            Order.objects.filter(pk=self.order.pk).update(status=Order.Status.CLOSED)
            DiningTable.objects.filter(pk=self.order.table_id).update(status=DiningTable.Status.CLEANING)