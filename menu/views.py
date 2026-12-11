from django.shortcuts import render
from dashboard.role_gate import role_required
from .models import Category, MenuItem


@role_required("menu")
def menu_showcase(request):
    selected_category = request.GET.get("category", "").strip()
    only_specials = request.GET.get("specials") == "1"

    categories = Category.objects.filter(is_active=True)
    items = MenuItem.objects.filter(is_available=True).select_related("category")

    if selected_category:
        items = items.filter(category__pk=selected_category)
    if only_specials:
        items = items.filter(is_chef_special=True)

    context = {
        "active_nav": "menu",
        "categories": categories,
        "items": items,
        "selected_category": selected_category,
        "only_specials": only_specials,
    }
    return render(request, "menu/showcase.html", context)