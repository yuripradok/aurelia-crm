
from django.contrib import admin
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 1
    fields = ("menu_item", "quantity", "unit_price", "line_total", "special_instructions", "kitchen_status")
    readonly_fields = ("unit_price", "line_total")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "table",
        "source",
        "status",
        "payment_status",
        "subtotal",
        "service_fee",
        "total_amount",
        "paid_amount",
        "created_at",
    )
    list_filter = ("source", "status", "payment_status", "table__zone")
    search_fields = ("number", "table__number", "guest_note")
    readonly_fields = ("number", "subtotal", "service_fee", "total_amount", "paid_amount", "created_at", "updated_at")
    inlines = [OrderItemInline]
    ordering = ("-created_at",)