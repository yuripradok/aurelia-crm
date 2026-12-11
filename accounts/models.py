# from django.db import models

# Create your models here.
from django.conf import settings
from django.db import models


class StaffProfile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Boshqaruvchi / Admin"
        MANAGER = "manager", "Zal va Bron menejeri"
        WAITER = "waiter", "Ofitsiant"
        CHEF = "chef", "Oshpaz (KDS)"
        CASHIER = "cashier", "Kassir"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
        verbose_name="Foydalanuvchi",
    )
    role = models.CharField(
        "Lavozimi / Roli",
        max_length=20,
        choices=Role.choices,
        default=Role.WAITER,
    )
    phone = models.CharField("Telefon raqami", max_length=30, blank=True)
    is_on_shift = models.BooleanField("Smenada", default=True)
    updated_at = models.DateTimeField("Yangilangan vaqt", auto_now=True)

    class Meta:
        verbose_name = "Xodim profili"
        verbose_name_plural = "Xodim profillari"

    def __str__(self):
        full_name = self.user.get_full_name() or self.user.username
        return f"{full_name} ({self.get_role_display()})"