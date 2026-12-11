
from django.contrib import admin
from .models import CashShift, Payment


@admin.register(CashShift)
class CashShiftAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "cashier",
        "status",
        "opened_at",
        "closed_at",
        "opening_cash",
        "cash_sales",
        "card_and_digital_sales",
        "total_refunds",
        "expected_cash_in_drawer",
        "closing_cash_declared",
        "cash_difference",
    )
    list_filter = ("status", "opened_at")
    search_fields = ("cashier__username", "cashier__first_name", "cashier__last_name", "note")
    ordering = ("-opened_at",)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "shift",
        "method",
        "amount",
        "payer_label",
        "is_refund",
        "cashier",
        "created_at",
    )
    list_filter = ("method", "is_refund", "created_at")
    search_fields = ("order__number", "payer_label", "transaction_ref")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)