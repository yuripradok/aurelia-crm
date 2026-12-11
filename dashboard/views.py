from datetime import date, timedelta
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
    get_current_role,
    role_required,
    set_role_session,
)

SESSION_STAFF_CATEGORIES_KEY = "crm_staff_categories"
SESSION_VACANCIES_KEY = "crm_vacancies"
SESSION_ATTENDANCE_KEY = "crm_attendance_logs"
SESSION_WELCOME_BANNER_KEY = "crm_welcome_banner"


def _default_categories():
    return [
        {"id": "hall", "title": "Zal va Bron menejeri", "count": 2, "salary": "4 500 000 so‘m", "shift_time": "09:00 – 21:00"},
        {"id": "waiter", "title": "Ofitsiant", "count": 6, "salary": "3 200 000 so‘m + %", "shift_time": "10:00 – 23:00"},
        {"id": "kitchen", "title": "Oshpaz (KDS)", "count": 4, "salary": "5 500 000 so‘m", "shift_time": "08:30 – 22:30"},
        {"id": "cashier", "title": "Kassir", "count": 2, "salary": "4 200 000 so‘m", "shift_time": "09:00 – 23:00"},
    ]


def _default_vacancies():
    return [
        {
            "id": 1,
            "role_title": "Ofitsiant (Kechki smena)",
            "openings": 2,
            "salary_offer": "3 500 000 so‘m + bonus",
            "status": "Ochiq",
            "note": "Tajriba yoki tez o‘rganish qobiliyati muhim",
        },
        {
            "id": 2,
            "role_title": "Issiq taomlar oshpazi",
            "openings": 1,
            "salary_offer": "6 000 000 so‘m",
            "status": "Ochiq",
            "note": "KDS tizimida tezkor ishlash",
        },
    ]


def _default_attendance(target_date_str):
    return [
        {
            "staff_name": "Jasur Karimov",
            "role_label": "Zal va Bron menejeri",
            "date": target_date_str,
            "status": "Keldi",
            "reason": "Smena vaqtida ochildi",
        },
        {
            "staff_name": "Madina Aliyeva",
            "role_label": "Ofitsiant",
            "date": target_date_str,
            "status": "Keldi",
            "reason": "1-zalga biriktirilgan",
        },
        {
            "staff_name": "Sardorbek",
            "role_label": "Oshpaz (KDS)",
            "date": target_date_str,
            "status": "Kelmadi",
            "reason": "Shifokor ko‘rigida (ma’lumotnoma taqdim etilgan)",
        },
    ]


def _get_categories(request):
    data = request.session.get(SESSION_STAFF_CATEGORIES_KEY)
    if not data:
        data = _default_categories()
        request.session[SESSION_STAFF_CATEGORIES_KEY] = data
    return data


def _get_vacancies(request):
    data = request.session.get(SESSION_VACANCIES_KEY)
    if not data:
        data = _default_vacancies()
        request.session[SESSION_VACANCIES_KEY] = data
    return data


def _get_attendance(request, target_date_str):
    store = request.session.get(SESSION_ATTENDANCE_KEY, {})
    if target_date_str not in store:
        store[target_date_str] = _default_attendance(target_date_str)
        request.session[SESSION_ATTENDANCE_KEY] = store
    return store[target_date_str]


def _role_options():
    return [{"key": k, "label": v["label"]} for k, v in ROLES.items()]


def role_login(request):
    if request.method == "POST":
        role_key = request.POST.get("role", "").strip()
        pin = request.POST.get("pin", "").strip()
        staff_name = request.POST.get("staff_name", "").strip()

        role_cfg = ROLES.get(role_key)
        if not role_cfg:
            messages.error(request, "Iltimos, smena rolini tanlang.")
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
        resolved_name = request.session.get(SESSION_STAFF_NAME_KEY) or role_cfg["label"]
        request.session[SESSION_WELCOME_BANNER_KEY] = {
            "staff_name": resolved_name,
            "role_label": role_cfg["label"],
        }
        return redirect(role_cfg["home_url"])

    list(messages.get_messages(request))

    return render(
        request,
        "dashboard/role_login.html",
        {"active_nav": "dashboard", "role_options": _role_options()},
    )


def role_logout(request):
    clear_role_session(request)
    request.session.pop(SESSION_WELCOME_BANNER_KEY, None)
    list(messages.get_messages(request))
    return redirect("dashboard:role_login")


def _pop_welcome_banner(request):
    return request.session.pop(SESSION_WELCOME_BANNER_KEY, None)


@role_required("team")
def team_operations(request):
    current_role = get_current_role(request)
    is_manager = current_role == "manager"
    welcome_banner = _pop_welcome_banner(request)

    today = timezone.localdate()
    date_str = request.GET.get("date", "").strip()
    selected_date = today
    if date_str:
        try:
            selected_date = date.fromisoformat(date_str)
        except ValueError:
            selected_date = today
    selected_date_str = selected_date.isoformat()

    categories = _get_categories(request)
    vacancies = _get_vacancies(request)
    attendance_list = _get_attendance(request, selected_date_str)

    if request.method == "POST":
        action = request.POST.get("action", "").strip()

        if action == "update_category":
            if not is_manager:
                messages.error(request, "Ishchilar soni va maoshini faqat Boshqaruvchi o‘zgartira oladi.")
                return redirect(f"/team/?date={selected_date_str}")

            cat_id = request.POST.get("cat_id", "").strip()
            count_raw = request.POST.get("count", "0").strip()
            salary_val = request.POST.get("salary", "").strip()
            shift_val = request.POST.get("shift_time", "").strip()
            try:
                cnt = max(0, int(count_raw))
                for item in categories:
                    if item["id"] == cat_id:
                        item["count"] = cnt
                        if salary_val:
                            item["salary"] = salary_val
                        if shift_val:
                            item["shift_time"] = shift_val
                        break
                request.session[SESSION_STAFF_CATEGORIES_KEY] = categories
                messages.success(request, "Ishchi toifasi ma’lumotlari yangilandi.")
            except ValueError:
                messages.error(request, "Ishchilar sonini to‘g‘ri kiriting.")
            return redirect(f"/team/?date={selected_date_str}")

        elif action == "add_vacancy":
            if not is_manager:
                messages.error(request, "Yangi vakansiya e’lonini faqat Boshqaruvchi joylashtira oladi.")
                return redirect(f"/team/?date={selected_date_str}")

            role_title = request.POST.get("role_title", "").strip()
            openings_raw = request.POST.get("openings", "1").strip()
            salary_offer = request.POST.get("salary_offer", "").strip()
            note = request.POST.get("note", "").strip()

            if role_title and salary_offer:
                try:
                    openings = max(1, int(openings_raw))
                    next_id = max([v["id"] for v in vacancies], default=0) + 1
                    vacancies.append(
                        {
                            "id": next_id,
                            "role_title": role_title,
                            "openings": openings,
                            "salary_offer": salary_offer,
                            "status": "Ochiq",
                            "note": note or "Suhbat asosida qabul qilinadi",
                        }
                    )
                    request.session[SESSION_VACANCIES_KEY] = vacancies
                    messages.success(request, f"«{role_title}» bo‘yicha vakansiya e’loni qo‘shildi.")
                except ValueError:
                    messages.error(request, "Bo‘sh o‘rinlar sonini to‘g‘ri kiriting.")
            else:
                messages.error(request, "Lavozim nomi va taklif etilayotgan maoshni kiriting.")
            return redirect(f"/team/?date={selected_date_str}")

        elif action == "toggle_vacancy":
            if not is_manager:
                messages.error(request, "Vakansiya holatini faqat Boshqaruvchi o‘zgartira oladi.")
                return redirect(f"/team/?date={selected_date_str}")

            vac_id_raw = request.POST.get("vac_id", "").strip()
            try:
                vac_id = int(vac_id_raw)
                for v in vacancies:
                    if v["id"] == vac_id:
                        v["status"] = "Yopilgan" if v["status"] == "Ochiq" else "Ochiq"
                        break
                request.session[SESSION_VACANCIES_KEY] = vacancies
                messages.success(request, "Vakansiya holati yangilandi.")
            except ValueError:
                messages.error(request, "Vakansiya topilmadi.")
            return redirect(f"/team/?date={selected_date_str}")

        elif action == "log_attendance":
            staff_name = request.POST.get("staff_name", "").strip()
            role_label = request.POST.get("role_label", "").strip()
            status_val = request.POST.get("status", "Keldi").strip()
            reason_val = request.POST.get("reason", "").strip()

            if not staff_name:
                staff_name = request.session.get(SESSION_STAFF_NAME_KEY) or ROLES[current_role]["label"]
            if not role_label:
                role_label = ROLES[current_role]["label"]

            if status_val not in {"Keldi", "Kelmadi", "Kechikdi", "Sababli"}:
                status_val = "Keldi"

            if not reason_val:
                reason_val = "Izoh kiritilmagan"

            store = request.session.get(SESSION_ATTENDANCE_KEY, {})
            day_logs = store.get(selected_date_str, attendance_list)
            day_logs.insert(
                0,
                {
                    "staff_name": staff_name,
                    "role_label": role_label,
                    "date": selected_date_str,
                    "status": status_val,
                    "reason": reason_val,
                },
            )
            store[selected_date_str] = day_logs
            request.session[SESSION_ATTENDANCE_KEY] = store
            messages.success(request, f"{staff_name} ({status_val}) bo‘yicha kirdi-chiqdi qayd etildi.")
            return redirect(f"/team/?date={selected_date_str}")

    week_start = selected_date - timedelta(days=selected_date.weekday())
    week_days = []
    uz_days = ["Du", "Se", "Cho", "Pa", "Ju", "Sha", "Ya"]
    store_all = request.session.get(SESSION_ATTENDANCE_KEY, {})
    for i in range(7):
        d = week_start + timedelta(days=i)
        d_iso = d.isoformat()
        d_logs = store_all.get(d_iso, [])
        came_cnt = sum(1 for x in d_logs if x.get("status") in {"Keldi", "Kechikdi"})
        absent_cnt = sum(1 for x in d_logs if x.get("status") in {"Kelmadi", "Sababli"})
        week_days.append(
            {
                "iso": d_iso,
                "label": f"{uz_days[i]} · {d.strftime('%d.%m')}",
                "is_selected": d_iso == selected_date_str,
                "came_cnt": came_cnt,
                "absent_cnt": absent_cnt,
            }
        )

    total_staff_count = sum(c.get("count", 0) for c in categories)
    open_vacancies_count = sum(1 for v in vacancies if v.get("status") == "Ochiq")
    open_positions_total = sum(v.get("openings", 0) for v in vacancies if v.get("status") == "Ochiq")

    came_today = sum(1 for x in attendance_list if x.get("status") == "Keldi")
    absent_today = sum(1 for x in attendance_list if x.get("status") in {"Kelmadi", "Sababli"})

    context = {
        "active_nav": "team",
        "welcome_banner": welcome_banner,
        "is_manager": is_manager,
        "selected_date": selected_date_str,
        "week_days": week_days,
        "categories": categories,
        "vacancies": vacancies,
        "attendance_list": attendance_list,
        "total_staff_count": total_staff_count,
        "open_vacancies_count": open_vacancies_count,
        "open_positions_total": open_positions_total,
        "came_today": came_today,
        "absent_today": absent_today,
        "role_choices": [v["label"] for v in ROLES.values()],
    }
    return render(request, "dashboard/team.html", context)


@role_required("dashboard")
def home_dashboard(request):
    welcome_banner = _pop_welcome_banner(request)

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
        "welcome_banner": welcome_banner,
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