
from django.contrib import admin
from .models import Category, MenuItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "sort_order", "is_active", "tagline")
    list_filter = ("is_active",)
    list_editable = ("sort_order", "is_active")
    search_fields = ("name", "tagline")
    ordering = ("sort_order", "name")


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "price",
        "prep_minutes",
        "spice_level",
        "is_chef_special",
        "is_popular",
        "is_available",
    )
    list_filter = ("category", "spice_level", "is_chef_special", "is_popular", "is_available")
    list_editable = ("price", "is_chef_special", "is_popular", "is_available")
    search_fields = ("name", "appetizing_description", "ingredients")
    ordering = ("category__sort_order", "-is_chef_special", "-is_popular", "name")