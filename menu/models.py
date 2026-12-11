from decimal import Decimal
from django.db import models


class Category(models.Model):
    name = models.CharField("Kategoriya nomi", max_length=100, unique=True)
    tagline = models.CharField(
        "Ishtaha ochuvchi qisqa shior",
        max_length=180,
        blank=True,
        help_text="Masalan: Cho‘g‘da pishgan, xushbo‘y va sersuv taomlar",
    )
    sort_order = models.PositiveSmallIntegerField("Tartib raqami", default=1)
    is_active = models.BooleanField("Menyuda ko‘rinsin", default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Menyu kategoriyasi"
        verbose_name_plural = "Menyu kategoriyalari"

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    class SpiceLevel(models.TextChoices):
        NONE = "none", "Achchiq emas"
        MILD = "mild", "Yengil achchiq"
        MEDIUM = "medium", "O‘rtacha achchiq"
        HOT = "hot", "Juda achchiq"

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="items",
        verbose_name="Kategoriya",
    )
    name = models.CharField("Taom / Ichimlik nomi", max_length=140)
    appetizing_description = models.TextField(
        "Ishtaha ochuvchi tavsif",
        blank=True,
        help_text="Masalan: Tandirda qizargan yumshoq qo‘zichoq go‘shti, rozmarin va anor sousi bilan",
    )
    ingredients = models.CharField("Asosiy masalliqlar / Allergenlar", max_length=255, blank=True)
    price = models.DecimalField("Narxi (so‘m)", max_digits=12, decimal_places=2, default=Decimal("0.00"))
    prep_minutes = models.PositiveSmallIntegerField("Tayyorlanish vaqti (daqiqa)", default=15)
    portion_info = models.CharField("Porsiya hajmi", max_length=60, blank=True, default="1 porsiya")
    spice_level = models.CharField(
        "Achchiqlik darajasi",
        max_length=15,
        choices=SpiceLevel.choices,
        default=SpiceLevel.NONE,
    )
    is_chef_special = models.BooleanField("Chef tavsiyasi", default=False)
    is_popular = models.BooleanField("Bugun juda mashhur", default=False)
    is_available = models.BooleanField("Sotuvda bor", default=True)
    image = models.ImageField("Taom surati", upload_to="menu_items/", blank=True, null=True)
    image_url = models.URLField("Tashqi rasm havolasi (ixtiyoriy)", blank=True)
    created_at = models.DateTimeField("Qo‘shilgan vaqt", auto_now_add=True)

    class Meta:
        ordering = ["category__sort_order", "-is_chef_special", "-is_popular", "name"]
        verbose_name = "Menyu taomi"
        verbose_name_plural = "Menyu taomlari"

    def __str__(self):
        return f"{self.name} — {self.price:,.0f} so‘m"

    @property
    def display_image(self):
        if self.image:
            return self.image.url
        return self.image_url