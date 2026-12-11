# from django.db import models

# Create your models here.
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Zone(models.Model):
    name = models.CharField("Zona nomi", max_length=80, unique=True)
    description = models.CharField("Tavsif / Atmosfera", max_length=220, blank=True)
    sort_order = models.PositiveSmallIntegerField("Tartib raqami", default=1)
    is_active = models.BooleanField("Faol", default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Zona"
        verbose_name_plural = "Zonalar"

    def __str__(self):
        return self.name


class DiningTable(models.Model):
    class Status(models.TextChoices):
        FREE = "free", "Bo‘sh"
        OCCUPIED = "occupied", "Band (Mehmon o‘tiribdi)"
        RESERVED = "reserved", "Bron qilingan"
        CLEANING = "cleaning", "Tozalanmoqda"

    zone = models.ForeignKey(
        Zone,
        on_delete=models.PROTECT,
        related_name="tables",
        verbose_name="Zona",
    )
    number = models.CharField("Stol raqami", max_length=20, unique=True)
    seats = models.PositiveSmallIntegerField("O‘rindiqlar soni", default=4)
    status = models.CharField(
        "Holati",
        max_length=20,
        choices=Status.choices,
        default=Status.FREE,
    )
    assigned_waiter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tables",
        verbose_name="Biriktirilgan ofitsiant",
    )
    is_active = models.BooleanField("Faol", default=True)

    class Meta:
        ordering = ["zone__sort_order", "number"]
        verbose_name = "Stol"
        verbose_name_plural = "Stollar"

    def __str__(self):
        return f"Stol №{self.number} ({self.zone.name}, {self.seats} kishi)"


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        CONFIRMED = "confirmed", "Tasdiqlangan"
        SEATED = "seated", "Mehmon joylashdi"
        CANCELLED = "cancelled", "Bekor qilingan"
        NO_SHOW = "no_show", "Kelmadi"

    code = models.CharField("Bron kodi", max_length=24, unique=True, editable=False)
    table = models.ForeignKey(
        DiningTable,
        on_delete=models.PROTECT,
        related_name="reservations",
        verbose_name="Stol",
    )
    guest_name = models.CharField("Mehmon ismi", max_length=120)
    guest_phone = models.CharField("Telefon raqami", max_length=30)
    guests_count = models.PositiveSmallIntegerField("Mehmonlar soni", default=2)
    reservation_start = models.DateTimeField("Kelish vaqti")
    duration_minutes = models.PositiveSmallIntegerField("Davomiyligi (daqiqa)", default=120)
    note = models.CharField("Maxsus istak / Eslatma", max_length=255, blank=True)
    status = models.CharField(
        "Holati",
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    created_at = models.DateTimeField("Yaratilgan vaqt", auto_now_add=True)

    class Meta:
        ordering = ["reservation_start"]
        verbose_name = "Stol broni"
        verbose_name_plural = "Stol bronlari"

    def __str__(self):
        return f"{self.code} — {self.guest_name} (Stol №{self.table.number})"

    @property
    def reservation_end(self):
        return self.reservation_start + timedelta(minutes=self.duration_minutes)

    def clean(self):
        errors = {}
        if self.guests_count < 1:
            errors["guests_count"] = "Mehmonlar soni kamida 1 nafar bo‘lishi kerak."

        if self.table_id and self.guests_count > self.table.seats:
            errors["guests_count"] = (
                f"Stol №{self.table.number} sig‘imi {self.table.seats} kishilik. "
                f"{self.guests_count} kishi uchun kattaroq stol tanlang."
            )

        if self.table_id and self.reservation_start and self.duration_minutes:
            if self.status in [self.Status.PENDING, self.Status.CONFIRMED, self.Status.SEATED]:
                start = self.reservation_start
                end = self.reservation_end
                # Baza darajasida kesishuvchi vaqtlarni tekshirish
                candidates = Reservation.objects.filter(
                    table=self.table,
                    status__in=[self.Status.PENDING, self.Status.CONFIRMED, self.Status.SEATED],
                )
                if self.pk:
                    candidates = candidates.exclude(pk=self.pk)

                for item in candidates:
                    if item.reservation_start < end and item.reservation_end > start:
                        errors["reservation_start"] = (
                            f"Stol №{self.table.number} ushbu vaqt oralig‘ida ({item.code}) band qilingan."
                        )
                        break

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.code:
            stamp = timezone.now().strftime("%y%m%d")
            seq = Reservation.objects.count() + 101
            self.code = f"BR-{stamp}-{seq}"

        self.full_clean()
        super().save(*args, **kwargs)