from django.contrib import admin
from .models import Zone, DiningTable, Reservation


class DiningTableInline(admin.TabularInline):
    model = DiningTable
    extra = 1
    fields = ("number", "seats", "status", "assigned_waiter", "is_active")


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "sort_order", "is_active", "description")
    list_filter = ("is_active",)
    list_editable = ("sort_order", "is_active")
    search_fields = ("name", "description")
    inlines = [DiningTableInline]


@admin.register(DiningTable)
class DiningTableAdmin(admin.ModelAdmin):
    list_display = ("number", "zone", "seats", "status", "assigned_waiter", "is_active")
    list_filter = ("zone", "status", "is_active")
    list_editable = ("seats", "status", "assigned_waiter", "is_active")
    search_fields = ("number", "zone__name")
    ordering = ("zone__sort_order", "number")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "table",
        "guest_name",
        "guest_phone",
        "guests_count",
        "reservation_start",
        "duration_minutes",
        "status",
    )
    list_filter = ("status", "table__zone", "reservation_start")
    list_editable = ("status",)
    search_fields = ("code", "guest_name", "guest_phone", "table__number")
    readonly_fields = ("code", "created_at")
    ordering = ("-reservation_start",)