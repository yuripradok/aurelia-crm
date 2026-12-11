from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from hall.models import DiningTable, Reservation
from menu.models import MenuItem


class Order(models.Model):
    class Source(models.TextChoices):
        WAITER = "waiter", "Ofitsiant orqali"
        GUEST_QR = "guest_qr", "Mehmon QR-menyu orqali"
        RESERVATION = "reservation", "Oldindan bron buyurtmasi"

    class Status(models.TextChoices):
        NEW = "new", "Yangi buyurtma"
        PREPARING = "preparing", "Oshxonada tayyorlanmoqda"
        READY = "ready", "Tayyor (Olib chiqishga)"
        SERVED = "served", "Stolga tortildi"
        CLOSED = "closed", "Yakunlangan (To‘langan)"
        CANCELLED = "cancelled", "Bekor qilingan"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "To‘lanmagan"
        PARTIAL = "partial", "Qisman to‘langan"
        PAID = "paid", "To‘liq to‘langan"
        REFUNDED = "refunded", "Qaytarilgan"

    number = models.CharField("Buyurtma raqami", max_length=24, unique=True, editable=False)
    table = models.ForeignKey(
        DiningTable,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="Stol",
    )
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="Bog‘langan bron",
    )
    waiter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="served_orders",
        verbose_name="Mas'ul ofitsiant",
    )
    source = models.CharField(
        "Buyurtma manbasi",
        max_length=20,
        choices=Source.choices,
        default=Source.WAITER,
    )
    status = models.CharField(
        "Buyurtma holati",
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )
    payment_status = models.CharField(
        "To‘lov holati",
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    guest_note = models.CharField("Umumiy izoh", max_length=255, blank=True)

    service_percent = models.DecimalField(
        "Xizmat haqi (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("10.00"),
    )
    subtotal = models.DecimalField("Taomlar summasi", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    service_fee = models.DecimalField("Xizmat haqi summasi", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    discount_amount = models.DecimalField("Chegirma", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField("Jami to‘lanadigan summa", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    paid_amount = models.DecimalField("To‘langan summa", max_digits=12, decimal_places=2, default=Decimal("0.00"))

    created_at = models.DateTimeField("Ochilgan vaqt", auto_now_add=True)
    updated_at = models.DateTimeField("Yangilangan vaqt", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Buyurtma"
        verbose_name_plural = "Buyurtmalar"

    def __str__(self):
        return f"{self.number} — Stol №{self.table.number} ({self.get_status_display()})"

    @property
    def balance_due(self):
        remaining = self.total_amount - self.paid_amount
        return remaining if remaining > Decimal("0.00") else Decimal("0.00")

    def clean(self):
        if self.status == self.Status.CLOSED and self.payment_status != self.PaymentStatus.PAID:
            raise ValidationError(
                {"status": "To‘lov to‘liq amalga oshirilmagan buyurtmani yopib bo‘lmaydi!"}
            )

    def recalculate_totals(self, save=True):
        if self.pk:
            items_total = sum(
                (item.line_total for item in self.items.exclude(kitchen_status=OrderItem.KitchenStatus.CANCELLED)),
                Decimal("0.00"),
            )
        else:
            items_total = Decimal("0.00")

        self.subtotal = items_total
        self.service_fee = (self.subtotal * self.service_percent / Decimal("100.00")).quantize(Decimal("0.01"))
        raw_total = self.subtotal + self.service_fee - (self.discount_amount or Decimal("0.00"))
        self.total_amount = raw_total if raw_total > Decimal("0.00") else Decimal("0.00")

        if self.pk and hasattr(self, "payments"):
            paid = sum(
                (p.amount for p in self.payments.filter(is_refund=False)),
                Decimal("0.00"),
            )
            refunded = sum(
                (p.amount for p in self.payments.filter(is_refund=True)),
                Decimal("0.00"),
            )
            net_paid = paid - refunded
            self.paid_amount = net_paid if net_paid > Decimal("0.00") else Decimal("0.00")

        if self.total_amount > Decimal("0.00"):
            if self.paid_amount >= self.total_amount:
                self.payment_status = self.PaymentStatus.PAID
            elif self.paid_amount > Decimal("0.00"):
                self.payment_status = self.PaymentStatus.PARTIAL
            else:
                self.payment_status = self.PaymentStatus.UNPAID

        if save and self.pk:
            Order.objects.filter(pk=self.pk).update(
                subtotal=self.subtotal,
                service_fee=self.service_fee,
                total_amount=self.total_amount,
                paid_amount=self.paid_amount,
                payment_status=self.payment_status,
            )

    def save(self, *args, **kwargs):
        if not self.number:
            stamp = timezone.now().strftime("%y%m%d")
            seq = Order.objects.count() + 1001
            self.number = f"ORD-{stamp}-{seq}"

        self.full_clean()
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    class KitchenStatus(models.TextChoices):
        QUEUED = "queued", "Navbatda"
        COOKING = "cooking", "Tayyorlanmoqda"
        READY = "ready", "Tayyor"
        SERVED = "served", "Tortildi"
        CANCELLED = "cancelled", "Bekor qilindi"

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Buyurtma",
    )
    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name="Taom",
    )
    quantity = models.PositiveSmallIntegerField("Soni", default=1)
    unit_price = models.DecimalField("Birlik narxi", max_digits=12, decimal_places=2, blank=True)
    line_total = models.DecimalField("Jami summa", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    special_instructions = models.CharField(
        "Oshpazga izoh",
        max_length=200,
        blank=True,
        help_text="Masalan: Piyozsiz, ko‘kat ko‘proq, bolalar uchun",
    )
    kitchen_status = models.CharField(
        "Oshxona holati (KDS)",
        max_length=20,
        choices=KitchenStatus.choices,
        default=KitchenStatus.QUEUED,
    )
    created_at = models.DateTimeField("Buyurtma berilgan vaqt", auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Buyurtma tarkibi"
        verbose_name_plural = "Buyurtma tarkiblari"

    def __str__(self):
        return f"{self.menu_item.name} x{self.quantity} ({self.order.number})"

    def save(self, *args, **kwargs):
        if not self.unit_price and self.menu_item_id:
            self.unit_price = self.menu_item.price
        self.line_total = (Decimal(self.quantity) * Decimal(self.unit_price or "0.00")).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)
        self.order.recalculate_totals(save=True)

    def delete(self, *args, **kwargs):
        order = self.order
        super().delete(*args, **kwargs)
        order.recalculate_totals(save=True)