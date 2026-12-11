from decimal import Decimal
from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.utils import timezone
from billing.models import CashShift, Payment
from hall.models import DiningTable, Reservation
from menu.models import MenuItem
from orders.models import Order, OrderItem
from .role_gate import (
    ROLES,
    SESSION_STAFF_NAME_KEY,
    clear_role_session,
    role_required,
    set_role_session,
)


def _role_options():
    return [{"key": k, "label": v["label"]} for k, v in ROLES.items()]


def role_login(request):
    if request.method == "POST":
        role_key = request.POST.get("role", "").strip()
        pin = request.POST.get("pin", "").strip()
        staff_name = request.POST.get("staff_name", "").strip()

        role_cfg = ROLES.get(role_key)
        if not role_cfg:
            messages.error(request, "Iltimos, kim bo‘lib kirayotganingizni tanlang.")
            return render(
                request,
                "dashboard/role_login.html",
                {"active_nav": "dashboard", "role_options": _role_options()},
            )

        if pin != role_cfg["pin"]:
            messages.error(request, f"«{role_cfg['label']}» uchun kirish kodi noto‘g‘ri.")
            return render(
                request,
                "dashboard/role_login.html",
                {"active_nav": "dashboard", "role_options": _role_options()},
            )

        set_role_session(request, role_key, staff_name)
        messages.success(
            request,
            f"Xush kelibsiz, {request.session.get(SESSION_STAFF_NAME_KEY)} ({role_cfg['label']})!",
        )
        return redirect(role_cfg["home_url"])

    # GET so'rovda sessiyada yig'ilib qolgan eski xabarlarni o'qib tozalaymiz
    list(messages.get_messages(request))

    return render(
        request,
        "dashboard/role_login.html",
        {"active_nav": "dashboard", "role_options": _role_options()},
    )


def role_logout(request):
    clear_role_session(request)
    list(messages.get_messages(request))
    messages.info(request, "Rol sessiyasi yakunlandi. Qayta kirish uchun rol va kodni kiriting.")
    return redirect("dashboard:role_login")


@role_required("dashboard")
def home_dashboard(request):
    today = timezone.localdate()
    calc_date_str = request.GET.get("date", "").strip()
    run_calc = request.GET.get("calc") == "1"
    selected_date = today
    if calc_date_str:
        try:
            selected_date = timezone.datetime.fromisoformat(calc_date_str).date()
        except ValueError:
            selected_date = today

    today_payments = Payment.objects.filter(created_at__date=today)
    gross_paid = (
        today_payments.filter(is_refund=False).aggregate(s=Sum("amount"))["s"]
        or Decimal("0.00")
    )
    refunded = (
        today_payments.filter(is_refund=True).aggregate(s=Sum("amount"))["s"]
        or Decimal("0.00")
    )
    net_revenue = max(gross_paid - refunded, Decimal("0.00"))

    unpaid_orders = Order.objects.exclude(
        status__in=[Order.Status.CLOSED, Order.Status.CANCELLED]
    ).exclude(payment_status=Order.PaymentStatus.PAID)

    active_orders_count = Order.objects.exclude(
        status__in=[Order.Status.CLOSED, Order.Status.CANCELLED]
    ).count()

    tables = list(DiningTable.objects.filter(is_active=True))
    total_seats = sum(t.seats for t in tables)
    free_tables_count = sum(1 for t in tables if t.status == DiningTable.Status.FREE)
    occupied_tables_count = sum(1 for t in tables if t.status == DiningTable.Status.OCCUPIED)

    day_reservations = Reservation.objects.filter(
        reservation_start__date=selected_date
    ).exclude(status=Reservation.Status.CANCELLED)

    reserved_guests = day_reservations.aggregate(s=Sum("guests_count"))["s"] or 0
    reserved_seats = sum(r.table.seats for r in day_reservations.select_related("table"))
    occupied_seats_now = sum(t.seats for t in tables if t.status == DiningTable.Status.OCCUPIED)

    people_entered = reserved_guests + occupied_seats_now
    remaining_seats = max(total_seats - max(occupied_seats_now, reserved_seats), 0)

    day_order_items = (
        OrderItem.objects.filter(order__created_at__date=selected_date)
        .exclude(kitchen_status=OrderItem.KitchenStatus.CANCELLED)
        .exclude(order__status=Order.Status.CANCELLED)
        .select_related("menu_item", "order")
    )

    total_food_portions = day_order_items.aggregate(s=Sum("quantity"))["s"] or 0
    orders_count_day = (
        Order.objects.filter(created_at__date=selected_date)
        .exclude(status=Order.Status.CANCELLED)
        .count()
    )

    food_breakdown_map = {}
    for row in day_order_items:
        name = row.menu_item.name
        food_breakdown_map[name] = food_breakdown_map.get(name, 0) + row.quantity

    food_breakdown = [
        {"name": name, "qty": qty}
        for name, qty in sorted(food_breakdown_map.items(), key=lambda x: x[1], reverse=True)
    ]

    chef_specials = MenuItem.objects.filter(
        is_available=True, is_chef_special=True
    )[:4]
    open_shift = CashShift.objects.filter(status=CashShift.Status.OPEN).first()

    context = {
        "active_nav": "dashboard",
        "selected_date": selected_date.isoformat(),
        "run_calc": run_calc,
        "net_revenue": net_revenue,
        "refunded": refunded,
        "active_orders_count": active_orders_count,
        "unpaid_orders_count": unpaid_orders.count(),
        "unpaid_orders": unpaid_orders[:6],
        "free_tables_count": free_tables_count,
        "occupied_tables_count": occupied_tables_count,
        "total_tables_count": len(tables),
        "total_seats": total_seats,
        "people_entered": people_entered,
        "remaining_seats": remaining_seats,
        "total_food_portions": total_food_portions,
        "orders_count_day": orders_count_day,
        "food_breakdown": food_breakdown,
        "chef_specials": chef_specials,
        "open_shift": open_shift,
    }
    return render(request, "dashboard/home.html", context)